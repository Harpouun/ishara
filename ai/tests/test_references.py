import numpy as np

from helpers import frame
from ishara.config import REST_S
from ishara.data.references import repetitions

FPS = 30.0


def recording(pattern: list[tuple[bool, float]]) -> np.ndarray:
    rng = np.random.default_rng(0)
    return np.stack([frame(up, rng) for up, seconds in pattern for _ in range(round(seconds * FPS))])


def test_each_repetition_between_lowered_hands_is_one_clip():
    raws = recording([(False, 0.5), (True, 0.6), (False, 0.6), (True, 0.6), (False, 0.6), (True, 0.6), (False, 1.0)])
    signs = repetitions(raws, FPS)
    assert len(signs) == 3
    assert all(abs(len(s.raw) / FPS - 0.6) < 2 / FPS for s in signs)


def test_repetition_still_raised_when_the_recording_stops_is_kept():
    raws = recording([(False, 0.5), (True, 0.6), (False, 2 * REST_S), (True, 0.6)])
    assert len(repetitions(raws, FPS)) == 2


def test_empty_recording_gives_no_clip():
    assert repetitions(np.zeros((0, *frame(False, np.random.default_rng(0)).shape), np.float32), FPS) == []
