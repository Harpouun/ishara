import numpy as np

from ishara.features.layout import (
    FACE_START,
    HAND_POINTS,
    LEFT_HAND_START,
    POSE_LEFT_SHOULDER,
    POSE_LEFT_WRIST,
    POSE_RIGHT_SHOULDER,
    POSE_RIGHT_WRIST,
    RIGHT_HAND_START,
    K,
)


def frame(hands_up: bool, rng: np.random.Generator, shift: float = 0.0, scale: float = 1.0) -> np.ndarray:
    """A plausible raw frame: shoulders 0.2 apart at y=0.4; hands at chest height when up, absent when down."""
    raw = np.full((K, 3), np.nan, np.float32)
    raw[:FACE_START] = rng.uniform(0.3, 0.7, (FACE_START, 3))
    raw[POSE_LEFT_SHOULDER] = (0.6, 0.4, 0.0)
    raw[POSE_RIGHT_SHOULDER] = (0.4, 0.4, 0.0)
    raw[FACE_START:LEFT_HAND_START] = rng.uniform(0.45, 0.55, (LEFT_HAND_START - FACE_START, 3))
    if hands_up:
        for start in (LEFT_HAND_START, RIGHT_HAND_START):
            raw[start : start + HAND_POINTS] = rng.uniform(0.4, 0.6, (HAND_POINTS, 3)) * (1, 1, 0.1)
        raw[[POSE_LEFT_WRIST, POSE_RIGHT_WRIST], 1] = 0.5
    else:
        raw[[POSE_LEFT_WRIST, POSE_RIGHT_WRIST], 1] = 0.95
    raw[..., :2] = (raw[..., :2] - 0.5) * scale + 0.5 + shift
    raw[..., 2] *= scale
    return raw
