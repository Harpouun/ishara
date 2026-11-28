"""LiveKit side of the worker: one RoomSession per conversation room.

It subscribes to the deaf person's sign-cam track only, feeds its frames to a SignPipeline
and publishes every message on the reliable `ishara` data topic.
"""

from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import Executor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
from ishara.features.extract import HolisticExtractor
from ishara.recognise import Recogniser
from livekit import rtc
from livekit.agents import AutoSubscribe, JobContext, JobProcess
from pydantic import ValidationError

from worker.config import (
    DATA_TOPIC,
    FRAME_QUEUE_SIZE,
    MAX_DISPATCH_METADATA_BYTES,
    PIPELINE_STOPPED_MESSAGE,
    RECOGNITION_THREADS,
    SIGN_CAM_TRACK,
    get_settings,
)
from worker.messages import (
    ControlContext,
    ControlReset,
    DispatchMetadata,
    WorkerError,
    WorkerErrorData,
    WorkerMessage,
    WorkerReady,
    WorkerReadyData,
    encode,
    parse_browser_message,
)
from worker.pipeline import CaptureClock, SignPipeline

logger = logging.getLogger("ishara.worker")

_RECOGNISER = "recogniser"
_RECOGNISE_POOL = "recognise_pool"


# LiveKit frame rotation metadata in the degrees ishara's extractor takes.
ROTATION_DEGREES = {
    rtc.VideoRotation.VIDEO_ROTATION_0: 0,
    rtc.VideoRotation.VIDEO_ROTATION_90: 90,
    rtc.VideoRotation.VIDEO_ROTATION_180: 180,
    rtc.VideoRotation.VIDEO_ROTATION_270: 270,
}


def frame_input(event: rtc.VideoFrameEvent) -> tuple[np.ndarray, int]:
    """An RGB24 frame as an (H, W, 3) view without copying, and its rotation in degrees."""
    frame = event.frame
    rgb = np.frombuffer(frame.data, np.uint8).reshape(frame.height, frame.width, 3)
    return rgb, ROTATION_DEGREES[event.rotation]


def prewarm(proc: JobProcess, model_dir: Path) -> None:
    """Load the verified model once per job process, before any room is assigned to it."""
    proc.userdata[_RECOGNISER] = Recogniser(model_dir, get_settings().device)
    proc.userdata[_RECOGNISE_POOL] = ThreadPoolExecutor(
        max_workers=RECOGNITION_THREADS, thread_name_prefix="ishara-recognise"
    )


def parse_dispatch(metadata: str) -> DispatchMetadata:
    if len(metadata.encode("utf-8")) > MAX_DISPATCH_METADATA_BYTES:
        raise ValueError("dispatch metadata too large")
    return DispatchMetadata.model_validate_json(metadata)


async def entrypoint(ctx: JobContext) -> None:
    try:
        dispatch = parse_dispatch(ctx.job.metadata)
    except (ValueError, ValidationError):
        # Only the API dispatches with agent_name; anything else is not a conversation.
        logger.error("dispatch_rejected", extra={"room": ctx.job.room.name})
        ctx.shutdown(reason="invalid dispatch metadata")
        return
    session = RoomSession(
        room=ctx.room,
        recogniser=ctx.proc.userdata[_RECOGNISER],
        recognise_pool=ctx.proc.userdata[_RECOGNISE_POOL],
        context=dispatch.context,
        min_fps=get_settings().min_fps,
    )
    ctx.add_shutdown_callback(session.aclose)
    # Nothing is subscribed automatically; RoomSession picks sign-cam and ignores the rest.
    await ctx.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)
    session.start()


class RoomSession:
    def __init__(
        self,
        *,
        room: rtc.Room,
        recogniser: Recogniser,
        recognise_pool: Executor,
        context: str,
        min_fps: float,
    ) -> None:
        self._room = room
        self._recogniser = recogniser
        self._recognise_pool = recognise_pool
        self.context = context
        self._min_fps = min_fps
        self._joined = time.monotonic()
        self._pipeline: SignPipeline | None = None
        self._stream_task: asyncio.Task[None] | None = None
        self._sign_cam_sid: str | None = None
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self) -> None:
        self._room.on("track_published", self._on_track_published)
        self._room.on("track_subscribed", self._on_track_subscribed)
        self._room.on("track_unsubscribed", self._on_track_gone)
        self._room.on("participant_connected", self._on_participant_connected)
        self._room.on("data_received", self._on_data)
        self._joined = time.monotonic()
        for participant in self._room.remote_participants.values():
            self._spawn(self._send_ready([participant.identity]))
            for publication in participant.track_publications.values():
                self._on_track_published(publication, participant)
        logger.info(
            "room_joined",
            extra={"room": self._room.name, "model_version": self._recogniser.model_version},
        )

    async def publish(self, message: WorkerMessage, destinations: list[str] | None = None) -> None:
        try:
            await self._room.local_participant.publish_data(
                encode(message),
                reliable=True,
                topic=DATA_TOPIC,
                destination_identities=destinations or [],
            )
        except Exception as exc:
            # A lost message must not stop recognition for the rest of the conversation.
            logger.warning(
                "publish_failed",
                extra={
                    "room": self._room.name,
                    "type": message.type,
                    "exc_type": type(exc).__name__,
                },
            )

    async def handle_browser_data(self, payload: bytes) -> None:
        message = parse_browser_message(payload)
        if isinstance(message, ControlReset):
            if self._pipeline is not None:
                await self._pipeline.reset()
        elif isinstance(message, ControlContext):
            self.context = message.data.context
            logger.info("context_changed", extra={"room": self._room.name})

    async def aclose(self, reason: str = "") -> None:
        await self._stop_stream()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        logger.info("room_left", extra={"room": self._room.name})

    def _spawn(self, coro) -> None:
        # Room callbacks are synchronous; tasks are kept so they are not collected mid-flight.
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _send_ready(self, destinations: list[str]) -> None:
        ready = WorkerReady(data=WorkerReadyData(model_version=self._recogniser.model_version))
        await self.publish(ready, destinations)

    def _on_participant_connected(self, participant: rtc.RemoteParticipant) -> None:
        # Data sent before a participant joins never reaches it, so each one gets its own.
        self._spawn(self._send_ready([participant.identity]))

    def _on_data(self, packet: rtc.DataPacket) -> None:
        if packet.topic != DATA_TOPIC or packet.participant is None:
            return
        self._spawn(self.handle_browser_data(packet.data))

    def _on_track_published(
        self, publication: rtc.RemoteTrackPublication, participant: rtc.RemoteParticipant
    ) -> None:
        if (
            publication.kind == rtc.TrackKind.KIND_VIDEO
            and publication.name == SIGN_CAM_TRACK
            and self._sign_cam_sid is None
        ):
            self._sign_cam_sid = publication.sid
            publication.set_subscribed(True)

    def _on_track_subscribed(
        self,
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if publication.sid != self._sign_cam_sid or self._stream_task is not None:
            return
        pipeline = SignPipeline(
            extractor_factory=lambda: HolisticExtractor(self._recogniser.landmarker_path),
            recogniser=self._recogniser,
            recognise_pool=self._recognise_pool,
            publish=self.publish,
            min_fps=self._min_fps,
            room=self._room.name,
        )
        self._pipeline = pipeline
        self._stream_task = asyncio.create_task(self._stream(track, pipeline))
        logger.info("sign_cam_subscribed", extra={"room": self._room.name})

    def _on_track_gone(
        self,
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if publication.sid == self._sign_cam_sid:
            self._sign_cam_sid = None
            self._spawn(self._stop_stream())

    async def _stream(self, track: rtc.Track, pipeline: SignPipeline) -> None:
        # The ring buffer drops the oldest frame when the pipeline falls behind.
        stream = rtc.VideoStream(track, format=rtc.VideoBufferType.RGB24, capacity=FRAME_QUEUE_SIZE)
        clock = CaptureClock()
        runner = asyncio.create_task(pipeline.run())
        try:
            async for event in stream:
                rgb, rotation_deg = frame_input(event)
                t = clock.seconds(event.timestamp_us, time.monotonic() - self._joined)
                pipeline.offer(rgb, t, rotation_deg)
                if runner.done():
                    break
        finally:
            runner.cancel()
            (outcome,) = await asyncio.gather(runner, return_exceptions=True)
            await stream.aclose()
            await pipeline.aclose()
            if isinstance(outcome, Exception):
                logger.error(
                    "pipeline_stopped",
                    extra={"room": self._room.name, "exc_type": type(outcome).__name__},
                )
                error = WorkerErrorData(code="INTERNAL_ERROR", message=PIPELINE_STOPPED_MESSAGE)
                await self.publish(WorkerError(data=error))

    async def _stop_stream(self) -> None:
        task, self._stream_task, self._pipeline = self._stream_task, None, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
