"""The pipeline end to end on synthetic keypoints with the real segmenter, features and recogniser
(a tiny ONNX model). Only MediaPipe is replaced: each input frame carries the index of a keypoint
frame, so no video is needed."""

from __future__ import annotations

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from conftest import keypoints
from contract import validate
from ishara.config import MAX_SEGMENT_FRAMES, MESSAGE_END_FRAMES, REST_FRAMES
from ishara.recognise import Recogniser

from worker.config import MAX_FRAME_HEIGHT, MAX_FRAME_WIDTH
from worker.messages import encode
from worker.pipeline import FpsMeter, SignPipeline, fit_frame

FPS = 30.0
POLL_S = 0.001
WAIT_S = 20.0


class ScriptedExtractor:
    def __init__(self, frames: list[np.ndarray], failing: frozenset[int] = frozenset()) -> None:
        self.frames = frames
        self.failing = failing
        self.calls = 0
        self.timestamps: list[int] = []
        self.closed = False

    def __call__(self, rgb: np.ndarray, timestamp_ms: int) -> np.ndarray:
        self.calls += 1
        self.timestamps.append(timestamp_ms)
        index = int(rgb[0, 0, 0])
        if index in self.failing:
            raise RuntimeError("landmarker failed")
        return self.frames[index]

    def close(self) -> None:
        self.closed = True


def script(pattern: list[tuple[bool, int]]) -> list[np.ndarray]:
    rng = np.random.default_rng(0)
    return [keypoints(up, rng) for up, n in pattern for _ in range(n)]


def two_signs() -> list[np.ndarray]:
    return script(
        [
            (False, 5),
            (True, 20),
            (False, REST_FRAMES + 2),
            (True, 15),
            (False, MESSAGE_END_FRAMES + 1),
        ]
    )


def frame_carrying(index: int) -> np.ndarray:
    rgb = np.zeros((4, 4, 3), np.uint16)
    rgb[0, 0, 0] = index
    return rgb


async def until(condition, what: str) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + WAIT_S
    while not condition():
        if loop.time() > deadline:
            raise AssertionError(f"timed out waiting for {what}")
        await asyncio.sleep(POLL_S)


class Harness:
    def __init__(self, model_dir, extractor: ScriptedExtractor, fps: float = FPS) -> None:
        self.extractor = extractor
        self.fps = fps
        self.published: list[dict] = []
        self.pipeline = SignPipeline(
            extractor_factory=lambda: extractor,
            recogniser=Recogniser(model_dir),
            recognise_pool=ThreadPoolExecutor(max_workers=2),
            publish=self.publish,
            min_fps=30.0,
            room="conv-test",
        )
        self._task: asyncio.Task[None] | None = None

    async def publish(self, message) -> None:
        payload = json.loads(encode(message))
        validate("WorkerMessage", payload)
        self.published.append(payload)

    def start(self) -> None:
        self._task = asyncio.create_task(self.pipeline.run())

    async def feed(self, start: int, stop: int) -> None:
        for i in range(start, stop):
            self.pipeline.offer(frame_carrying(i), i / self.fps)
            await until(lambda i=i: self.extractor.calls > i, f"frame {i}")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        await self.pipeline.aclose()

    def types(self) -> list[str]:
        return [m["type"] for m in self.published]

    async def until_final(self, count: int = 1) -> None:
        await until(lambda: self.types().count("recognition.final") >= count, "recognition.final")


def run(scenario) -> Harness:
    return asyncio.run(asyncio.wait_for(scenario(), WAIT_S * 3))


def test_two_signs_produce_the_contract_sequence(model_dir):
    extractor = ScriptedExtractor(two_signs())

    async def scenario() -> Harness:
        h = Harness(model_dir, extractor)
        h.start()
        await h.feed(0, len(extractor.frames))
        await h.until_final()
        await h.stop()
        return h

    h = run(scenario)
    assert h.types() == [
        "signing.started",
        "recognition.partial",
        "recognition.partial",
        "signing.ended",
        "recognition.final",
    ]
    started, ended, final = h.published[0], h.published[3], h.published[4]["data"]
    assert started["data"]["segment_id"] == ended["data"]["segment_id"] == final["segment_id"]
    assert final["segment_id"] == "seg_0001"
    assert [s["index"] for s in final["signs"]] == [0, 1]
    assert final["signs"][0]["start_s"] == 0.0
    assert len(final["pauses"]) == 1
    assert final["model_version"] == "test-0.0"
    assert extractor.closed
    assert extractor.timestamps == sorted(set(extractor.timestamps))
    assert h.pipeline.dropped_frames == 0


def test_reset_discards_the_current_segment(model_dir):
    extractor = ScriptedExtractor(two_signs())

    async def scenario() -> Harness:
        h = Harness(model_dir, extractor)
        h.start()
        await h.feed(0, 15)
        await until(lambda: h.types() == ["signing.started"], "signing.started")
        await h.pipeline.reset()
        await h.feed(15, len(extractor.frames))
        await h.until_final()
        await h.stop()
        return h

    h = run(scenario)
    # Signing that continues after a reset is a new segment; the reset one never ends.
    finals = [m["data"]["segment_id"] for m in h.published if m["type"] == "recognition.final"]
    ended = [m["data"]["segment_id"] for m in h.published if m["type"] == "signing.ended"]
    assert finals == ended == ["seg_0002"]


def test_a_message_is_capped_at_the_segment_limit(model_dir):
    extractor = ScriptedExtractor(script([(True, MAX_SEGMENT_FRAMES + 10)]))

    async def scenario() -> Harness:
        h = Harness(model_dir, extractor)
        h.start()
        await h.feed(0, MAX_SEGMENT_FRAMES + 1)
        await h.until_final()
        await h.stop()
        return h

    h = run(scenario)
    ended = next(m for m in h.published if m["type"] == "signing.ended")
    assert ended["data"]["t"] == pytest.approx((MAX_SEGMENT_FRAMES - 1) / FPS, abs=1e-3)


def test_low_fps_is_reported_with_the_measured_rate(model_dir):
    extractor = ScriptedExtractor(script([(False, 60)]))

    async def scenario() -> Harness:
        h = Harness(model_dir, extractor, fps=15.0)
        h.start()
        await h.feed(0, 60)
        await until(lambda: h.published, "quality.warning")
        await h.stop()
        return h

    h = run(scenario)
    assert h.types() == ["quality.warning"], "repeats within WARNING_REPEAT_S are throttled"
    assert h.published[0]["data"]["reason"] == "low_fps"
    assert h.published[0]["data"]["measured_fps"] == pytest.approx(15.0, abs=0.5)


def test_full_frame_rate_raises_no_warning(model_dir):
    extractor = ScriptedExtractor(script([(False, 90)]))

    async def scenario() -> Harness:
        h = Harness(model_dir, extractor)
        h.start()
        await h.feed(0, 90)
        await h.stop()
        return h

    assert run(scenario).published == []


def test_extraction_failure_reports_pipeline_failed_and_recovers(model_dir):
    frames = two_signs()
    extractor = ScriptedExtractor(frames, failing=frozenset({10}))

    async def scenario() -> Harness:
        h = Harness(model_dir, extractor)
        h.start()
        await h.feed(0, len(frames))
        await h.until_final()
        await h.stop()
        return h

    h = run(scenario)
    error = next(m for m in h.published if m["type"] == "error")
    assert error["data"]["code"] == "PIPELINE_FAILED"
    assert h.types()[-1] == "recognition.final"
    assert h.published[-1]["data"]["segment_id"] == "seg_0002"


def test_a_full_queue_drops_the_oldest_frames(model_dir):
    extractor = ScriptedExtractor(script([(False, 5)]))

    async def scenario() -> Harness:
        h = Harness(model_dir, extractor)
        for i in range(5):
            h.pipeline.offer(frame_carrying(i), i / FPS)
        return h

    assert run(scenario).pipeline.dropped_frames == 3


def test_oversized_frames_are_subsampled():
    fitted = fit_frame(np.zeros((2160, 3840, 3), np.uint8))
    assert fitted.shape[0] <= MAX_FRAME_HEIGHT
    assert fitted.shape[1] <= MAX_FRAME_WIDTH
    small = np.zeros((480, 640, 3), np.uint8)
    assert fit_frame(small) is small


def test_fps_meter_needs_a_window_before_reporting():
    meter = FpsMeter()
    readings = [meter.tick(i / FPS) for i in range(61)]
    assert readings[0] is None
    assert readings[-1] == pytest.approx(FPS)
