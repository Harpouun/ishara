"""One sign-cam stream: frames -> ishara keypoints -> pause segmenter -> recogniser -> messages.

Recognition logic lives in the ishara package (Fatih). This module only moves frames and
results between the event loop and worker threads, bounds every buffer and keeps the order
of the messages the browser receives.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np
from ishara.segment import MessageEnded, PauseSegmenter, Sign, SigningStarted

from worker.config import (
    FPS_MAX_SAMPLES,
    FPS_TOLERANCE,
    FPS_WINDOW_S,
    FRAME_QUEUE_SIZE,
    PIPELINE_FAILED_MESSAGE,
    RESULT_QUEUE_SIZE,
    SEGMENT_ID_PREFIX,
    WARNING_REPEAT_S,
)
from worker.messages import (
    QualityWarning,
    QualityWarningData,
    Recognition,
    RecognitionFinal,
    RecognitionPartial,
    SegmentEvent,
    SigningEnded,
    WorkerError,
    WorkerErrorData,
    WorkerMessage,
)
from worker.messages import SigningStarted as SigningStartedMessage

logger = logging.getLogger("ishara.worker")

Publish = Callable[[WorkerMessage], Awaitable[None]]


class Extractor(Protocol):
    """ishara.features.extract.HolisticExtractor: RGB frame, increasing ms and the frame's
    rotation metadata -> raw (K, 3). It turns the frame upright itself."""

    def __call__(self, rgb: np.ndarray, timestamp_ms: int, rotation_deg: int) -> np.ndarray: ...

    def close(self) -> None: ...


class Recognises(Protocol):
    """ishara.recognise.Recogniser, the only place that turns a sign into glosses."""

    model_version: str

    def recognise_sign(self, sign: Sign, index: int, message_start: float) -> dict: ...

    def build_recognition(
        self, segment_id: str, message: MessageEnded, signs: list[dict]
    ) -> dict: ...


def upright_aspect(rgb: np.ndarray, rotation_deg: int) -> float:
    """Width / height of the frame once ishara.features turns it upright. The segmenter needs it
    to place its rest line; a quarter turn swaps the sides."""
    height, width = rgb.shape[:2]
    return height / width if rotation_deg % 180 else width / height


class CaptureClock:
    """Frame capture timestamps (microseconds) -> seconds since the worker joined the room.

    The segmenter measures pauses on these times, so they follow the camera, not the moment a
    frame reached the worker. The first frame anchors capture time to the receive clock; a
    timestamp that goes backwards (a restarted track) anchors again, never moving time back.
    """

    def __init__(self) -> None:
        self._anchor_us = 0
        self._anchor_s = 0.0
        self._last_us: int | None = None
        self._last_s = 0.0

    def seconds(self, timestamp_us: int, received_s: float) -> float:
        if self._last_us is None or timestamp_us < self._last_us:
            self._anchor_us = timestamp_us
            self._anchor_s = max(received_s, self._last_s)
        self._last_us = timestamp_us
        self._last_s = self._anchor_s + (timestamp_us - self._anchor_us) / 1_000_000
        return self._last_s


class FpsMeter:
    """Effective fps over the last FPS_WINDOW_S of processed frames."""

    def __init__(self) -> None:
        self._times: deque[float] = deque(maxlen=FPS_MAX_SAMPLES)

    def tick(self, t: float) -> float | None:
        self._times.append(t)
        while self._times and t - self._times[0] > FPS_WINDOW_S:
            self._times.popleft()
        span = t - self._times[0]
        # Too short a span after a gap or at start would read as a burst, not a rate.
        if span < FPS_WINDOW_S / 2:
            return None
        return (len(self._times) - 1) / span

    def clear(self) -> None:
        self._times.clear()


class Throttle:
    def __init__(self, interval_s: float) -> None:
        self._interval_s = interval_s
        self._last: float | None = None

    def ready(self, t: float) -> bool:
        if self._last is not None and t - self._last < self._interval_s:
            return False
        self._last = t
        return True


@dataclass
class _Segment:
    generation: int
    segment_id: str
    start_s: float
    signs: list[dict] = field(default_factory=list)
    sign_count: int = 0
    failed: bool = False


# Ordered output items: the frame loop produces them, the result loop publishes them.
@dataclass
class _Started:
    segment: _Segment
    t: float


@dataclass
class _SignResult:
    segment: _Segment
    future: asyncio.Future[dict]
    end_s: float


@dataclass
class _Ended:
    segment: _Segment
    message: MessageEnded


_Item = _Started | _SignResult | _Ended


class SignPipeline:
    """Runs one stream. Call offer() for every decoded frame, run() once, aclose() at the end."""

    def __init__(
        self,
        *,
        extractor_factory: Callable[[], Extractor],
        recogniser: Recognises,
        recognise_pool: Executor,
        publish: Publish,
        min_fps: float,
        room: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._extractor_factory = extractor_factory
        self._recogniser = recogniser
        self._recognise_pool = recognise_pool
        self._publish = publish
        self._min_fps = min_fps
        self._room = room
        self._clock = clock
        # MediaPipe in VIDEO mode keeps tracking state per stream and needs frames in order,
        # so extraction and segmentation run on one dedicated thread.
        self._extract_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ishara-extract")
        self._extractor: Extractor | None = None
        self._segmenter = PauseSegmenter()
        self._last_ms = -1
        self._frames: asyncio.Queue[tuple[np.ndarray, float, int]] = asyncio.Queue(FRAME_QUEUE_SIZE)
        self._results: asyncio.Queue[_Item] = asyncio.Queue(RESULT_QUEUE_SIZE)
        self._fps = FpsMeter()
        self._fps_warning = Throttle(WARNING_REPEAT_S)
        self._error_warning = Throttle(WARNING_REPEAT_S)
        self._generation = 0
        self._segment_seq = 0
        self._segment: _Segment | None = None
        self.dropped_frames = 0

    def offer(self, rgb: np.ndarray, t: float, rotation_deg: int) -> None:
        """Queue a frame as received, dropping the oldest when full.

        t: capture time in seconds since the worker joined (CaptureClock). rotation_deg: the
        frame's rotation metadata. Pixels are passed on untouched; ishara does all preprocessing.
        """
        if self._frames.full():
            self._frames.get_nowait()
            self.dropped_frames += 1
        self._frames.put_nowait((rgb, t, rotation_deg))

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        self._extractor = await loop.run_in_executor(self._extract_pool, self._extractor_factory)
        results = asyncio.create_task(self._publish_results())
        try:
            while True:
                rgb, t, rotation_deg = await self._frames.get()
                await self._process(loop, rgb, t, rotation_deg)
        finally:
            results.cancel()
            await asyncio.gather(results, return_exceptions=True)

    async def reset(self) -> None:
        """control.reset: forget the current segment; nothing more is sent for it."""
        self._generation += 1
        self._segment = None
        self._fps.clear()
        await asyncio.get_running_loop().run_in_executor(self._extract_pool, self._segmenter.reset)
        logger.info("segment_reset", extra={"room": self._room})

    async def aclose(self) -> None:
        loop = asyncio.get_running_loop()
        if self._extractor is not None:
            await loop.run_in_executor(self._extract_pool, self._extractor.close)
            self._extractor = None
        self._extract_pool.shutdown(wait=False, cancel_futures=True)

    def _step(
        self, rgb: np.ndarray, t: float, rotation_deg: int
    ) -> list[SigningStarted | Sign | MessageEnded]:
        if self._extractor is None:
            raise RuntimeError("run() creates the extractor before the first frame")
        # MediaPipe rejects a timestamp that does not increase, even by rounding.
        ms = max(int(t * 1000), self._last_ms + 1)
        self._last_ms = ms
        raw = self._extractor(rgb, ms, rotation_deg)
        return self._segmenter.push(raw, t, upright_aspect(rgb, rotation_deg))

    async def _process(
        self, loop: asyncio.AbstractEventLoop, rgb: np.ndarray, t: float, rotation_deg: int
    ) -> None:
        generation = self._generation
        try:
            events = await loop.run_in_executor(
                self._extract_pool, self._step, rgb, t, rotation_deg
            )
        except Exception as exc:
            self._log_failure("extraction_failed", self._segment, exc)
            await self._fail(self._segment, t)
            await self.reset()
            return
        if generation != self._generation:
            return  # a reset arrived while this frame was being processed
        for event in events:
            await self._results.put(self._item(loop, event))
        fps = self._fps.tick(t)
        if fps is not None and fps < self._min_fps * FPS_TOLERANCE and self._fps_warning.ready(t):
            logger.info("low_fps", extra={"room": self._room, "fps": round(fps, 1)})
            await self._publish(
                QualityWarning(
                    data=QualityWarningData(reason="low_fps", measured_fps=round(fps, 1))
                )
            )

    def _item(
        self, loop: asyncio.AbstractEventLoop, event: SigningStarted | Sign | MessageEnded
    ) -> _Item:
        if isinstance(event, SigningStarted):
            self._segment_seq += 1
            self._segment = _Segment(
                self._generation, f"{SEGMENT_ID_PREFIX}{self._segment_seq:04d}", event.t
            )
            return _Started(self._segment, event.t)
        segment = self._segment
        if segment is None:
            raise RuntimeError("the segmenter emits SigningStarted before any sign")
        if isinstance(event, Sign):
            future = loop.run_in_executor(
                self._recognise_pool,
                self._recogniser.recognise_sign,
                event,
                segment.sign_count,
                segment.start_s,
            )
            segment.sign_count += 1
            return _SignResult(segment, future, event.end_s)
        self._segment = None
        return _Ended(segment, event)

    async def _publish_results(self) -> None:
        while True:
            item = await self._results.get()
            segment = item.segment
            if segment.generation != self._generation or segment.failed:
                continue
            if isinstance(item, _Started):
                event = SegmentEvent(segment_id=segment.segment_id, t=round(item.t, 3))
                await self._publish(SigningStartedMessage(data=event))
            elif isinstance(item, _SignResult):
                await self._on_sign(item)
            else:
                await self._on_end(item)

    async def _on_sign(self, item: _SignResult) -> None:
        segment = item.segment
        started = self._clock()
        try:
            segment.signs.append(await item.future)
            # Partial: the signs so far; pauses and removed spans arrive with the final.
            recognition = self._recognition(segment, MessageEnded(item.end_s, segment.start_s))
        except Exception as exc:
            self._log_failure("recognition_failed", segment, exc)
            await self._fail(segment, item.end_s)
            return
        logger.info(
            "sign_recognised",
            extra={
                "room": self._room,
                "segment": segment.segment_id,
                "wait_ms": round((self._clock() - started) * 1000),
            },
        )
        await self._publish(RecognitionPartial(data=recognition))

    async def _on_end(self, item: _Ended) -> None:
        segment = item.segment
        await self._publish(
            SigningEnded(
                data=SegmentEvent(segment_id=segment.segment_id, t=round(item.message.t, 3))
            )
        )
        try:
            recognition = self._recognition(segment, item.message)
        except Exception as exc:
            self._log_failure("recognition_failed", segment, exc)
            await self._fail(segment, item.message.t)
            return
        logger.info(
            "segment_recognised",
            extra={
                "room": self._room,
                "segment": segment.segment_id,
                "model_version": self._recogniser.model_version,
                "signs": len(segment.signs),
                "dropped_frames": self.dropped_frames,
            },
        )
        await self._publish(RecognitionFinal(data=recognition))

    def _recognition(self, segment: _Segment, message: MessageEnded) -> Recognition:
        # The recogniser's dict is checked against the contract before it leaves the worker.
        return Recognition.model_validate(
            self._recogniser.build_recognition(segment.segment_id, message, segment.signs)
        )

    def _log_failure(self, event: str, segment: _Segment | None, exc: Exception) -> None:
        # Type only: messages of validation errors quote their input, which can hold glosses.
        logger.error(
            event,
            extra={
                "room": self._room,
                "segment": segment.segment_id if segment else None,
                "exc_type": type(exc).__name__,
            },
        )

    async def _fail(self, segment: _Segment | None, t: float) -> None:
        if segment is not None:
            segment.failed = True
        if self._error_warning.ready(t):
            await self._publish(
                WorkerError(
                    data=WorkerErrorData(code="PIPELINE_FAILED", message=PIPELINE_FAILED_MESSAGE)
                )
            )
