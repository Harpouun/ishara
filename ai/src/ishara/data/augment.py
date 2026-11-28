"""Signer-variation augmentation on raw landmarks, applied before feature extraction."""

import numpy as np

from ishara.config import (
    AUG_HAND_DROP_P,
    AUG_JITTER,
    AUG_MIRROR_P,
    AUG_ROTATE_DEG,
    AUG_SCALE,
    AUG_SHEAR,
    AUG_SHIFT,
)
from ishara.features.layout import LEFT_HAND_START, RIGHT_HAND_START, K

_MAX_DROP_FRAMES = 5


def augment(raw: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    r = raw.copy()
    if rng.random() < AUG_MIRROR_P:  # left-handed signers mirror the dominant hand
        r[..., 0] = 1 - r[..., 0]
        left, right = r[:, LEFT_HAND_START:RIGHT_HAND_START].copy(), r[:, RIGHT_HAND_START:].copy()
        r[:, LEFT_HAND_START:RIGHT_HAND_START], r[:, RIGHT_HAND_START:] = right, left
    angle = np.deg2rad(rng.uniform(-AUG_ROTATE_DEG, AUG_ROTATE_DEG))
    scale = rng.uniform(*AUG_SCALE)
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    shear = np.array([[1, rng.uniform(-AUG_SHEAR, AUG_SHEAR)], [0, 1]])
    m = rot @ shear * scale
    r[..., :2] = (r[..., :2] - 0.5) @ m.T + 0.5 + rng.uniform(-AUG_SHIFT, AUG_SHIFT, 2)
    r[..., 2] *= scale
    if rng.random() < AUG_HAND_DROP_P:  # the hand model drops out for a few frames in real video
        t0 = rng.integers(0, max(1, len(r) - _MAX_DROP_FRAMES))
        hand = (slice(LEFT_HAND_START, RIGHT_HAND_START), slice(RIGHT_HAND_START, K))[rng.integers(2)]
        r[t0 : t0 + rng.integers(1, _MAX_DROP_FRAMES), hand] = np.nan
    r[..., :2] += rng.normal(0, AUG_JITTER, r[..., :2].shape)
    return r
