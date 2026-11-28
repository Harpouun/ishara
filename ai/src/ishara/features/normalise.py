"""Raw landmarks -> model features. The only implementation; training and the worker both call it."""

import numpy as np

from ishara.config import FEATURE_CLIP, WINDOW_FRAMES
from ishara.features.layout import (
    FACE_START,
    HAND_MIDDLE_MCP,
    HAND_WRIST,
    LEFT_HAND_START,
    POSE_LEFT_SHOULDER,
    POSE_RIGHT_SHOULDER,
    RIGHT_HAND_START,
    K,
)

_EPS = 1e-4


def _fill_time(a: np.ndarray) -> np.ndarray:
    """Forward then backward fill frames that contain NaN, along time."""
    t = a.shape[0]
    ok = ~np.isnan(a.reshape(t, -1)).any(1)
    if not ok.any():
        return np.zeros_like(a)
    idx = np.where(ok, np.arange(t), 0)
    np.maximum.accumulate(idx, out=idx)
    idx[: np.argmax(ok)] = np.argmax(ok)
    return a[idx]


def features(raw: np.ndarray) -> np.ndarray:
    """raw (T, K, 3), NaN = missing -> (T, FEATURE_DIM) float32.

    Centred on the shoulder midpoint and scaled by shoulder width; hands also in wrist-centred, palm-scaled
    coordinates so handshape reads the same anywhere in space; missing hand = zeros plus a presence flag;
    positions then velocities.
    """
    if raw.ndim != 3 or raw.shape[1:] != (K, 3):
        raise ValueError(f"raw landmarks must be (T, {K}, 3), got {raw.shape}")
    raw = raw.astype(np.float32)
    t = len(raw)
    pose = _fill_time(raw[:, :FACE_START].copy())
    face = raw[:, FACE_START:LEFT_HAND_START]
    hands = (raw[:, LEFT_HAND_START:RIGHT_HAND_START], raw[:, RIGHT_HAND_START:])

    centre = ((pose[:, POSE_LEFT_SHOULDER, :2] + pose[:, POSE_RIGHT_SHOULDER, :2]) / 2)[:, None, :]
    width = np.linalg.norm(pose[:, POSE_LEFT_SHOULDER, :2] - pose[:, POSE_RIGHT_SHOULDER, :2], axis=-1)
    fallback = np.nanmedian(width) if np.isfinite(width).any() else 1.0
    scale = np.maximum(np.where(width > _EPS, width, fallback), _EPS)[:, None, None]

    def body_xy(p: np.ndarray) -> np.ndarray:
        return np.nan_to_num((p[..., :2] - centre) / scale).reshape(t, -1)

    parts = [body_xy(pose), body_xy(face)]
    flags = []
    for h in hands:
        present = ~np.isnan(h).any(axis=(1, 2))
        glob = np.concatenate([(h[..., :2] - centre) / scale, h[..., 2:3] / scale], -1)
        palm = np.linalg.norm(h[:, HAND_MIDDLE_MCP, :2] - h[:, HAND_WRIST, :2], axis=-1)[:, None, None]
        local = (h - h[:, HAND_WRIST : HAND_WRIST + 1]) / np.maximum(palm, _EPS)
        for block in (glob, local):
            parts.append(np.nan_to_num(np.where(present[:, None, None], block, 0)).reshape(t, -1))
        flags.append(present.astype(np.float32)[:, None])
    pos = np.concatenate(parts + flags, axis=1)
    vel = np.diff(pos, axis=0, prepend=pos[:1])
    return np.clip(np.concatenate([pos, vel], axis=1), -FEATURE_CLIP, FEATURE_CLIP).astype(np.float32)


FEATURE_DIM = features(np.zeros((2, K, 3), np.float32)).shape[1]


def resample(raw: np.ndarray, length: int) -> np.ndarray:
    """Nearest-frame temporal resampling to `length` frames."""
    idx = np.linspace(0, len(raw) - 1, length).round().astype(int)
    return raw[idx]


def active_span(raw: np.ndarray) -> tuple[int, int]:
    """First and last frame with a detected hand; the whole clip when no hand is ever seen."""
    present = ~np.isnan(raw[:, LEFT_HAND_START:]).all(axis=(1, 2))
    if not present.any():
        return 0, len(raw)
    idx = np.where(present)[0]
    return int(idx[0]), int(idx[-1]) + 1


def model_input(raw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """One sign (T, K, 3) -> encoder input (WINDOW_FRAMES, FEATURE_DIM) float32 and mask (WINDOW_FRAMES,) bool."""
    n = min(len(raw), WINDOW_FRAMES)
    x = np.zeros((WINDOW_FRAMES, FEATURE_DIM), np.float32)
    x[:n] = features(resample(raw, n))
    mask = np.zeros(WINDOW_FRAMES, bool)
    mask[:n] = True
    return x, mask
