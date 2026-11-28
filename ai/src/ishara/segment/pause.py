"""Pause segmenter: one sign = hands up until a short hands-down pause; one message ends after a long pause.

Chosen over sliding-window and motion-minimum segmentation by the lab test of 2026-11-28 (chained clips of an
unseen signer): with a 0.3 s hands-down pause it reached a 34% sign error rate and the right sign count 82% of the
time; without a pause every method failed. See decisions.md ADR-011.
"""

from dataclasses import dataclass, field

import numpy as np

from ishara.config import (
    MAX_SEGMENT_FRAMES,
    MAX_SIGN_FRAMES,
    MESSAGE_END_FRAMES,
    MIN_SIGN_FRAMES,
    REST_FRAMES,
    REST_LINE_SHOULDER_WIDTHS,
)
from ishara.features.layout import (
    LEFT_HAND_START,
    POSE_LEFT_SHOULDER,
    POSE_LEFT_WRIST,
    POSE_RIGHT_SHOULDER,
    POSE_RIGHT_WRIST,
    RIGHT_HAND_START,
)


def hands_up(raw: np.ndarray) -> bool:
    """True when a wrist is above the rest line. Pose wrists back up the hand model, which drops out near the face."""
    shoulder_y = np.nanmean(raw[[POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER], 1])
    width = abs(raw[POSE_LEFT_SHOULDER, 0] - raw[POSE_RIGHT_SHOULDER, 0])
    if not np.isfinite(shoulder_y) or not np.isfinite(width) or width <= 0:
        return not np.isnan(raw[LEFT_HAND_START:]).all()
    line = shoulder_y + REST_LINE_SHOULDER_WIDTHS * width
    wrists = (raw[LEFT_HAND_START, 1], raw[RIGHT_HAND_START, 1], raw[POSE_LEFT_WRIST, 1], raw[POSE_RIGHT_WRIST, 1])
    return any(np.isfinite(y) and y < line for y in wrists)


@dataclass
class SigningStarted:
    t: float


@dataclass
class Sign:
    """One sign's raw landmarks, ready for the recogniser."""

    raw: np.ndarray
    start_s: float
    end_s: float


@dataclass
class MessageEnded:
    t: float
    start_s: float
    pauses: list[tuple[float, float]] = field(default_factory=list)
    removed: list[tuple[float, float]] = field(default_factory=list)


Event = SigningStarted | Sign | MessageEnded


class PauseSegmenter:
    """Feed one raw frame (K, 3) at a time with its time in seconds since the stream started."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._in_message = False
        self._message_start = 0.0
        self._message_frames = 0
        self._sign: list[np.ndarray] = []
        self._sign_start = 0.0
        self._last_up = 0.0
        self._rest = 0
        self._rest_start: float | None = None
        self._pauses: list[tuple[float, float]] = []
        self._removed: list[tuple[float, float]] = []

    def push(self, raw: np.ndarray, t: float) -> list[Event]:
        events: list[Event] = []
        up = hands_up(raw)
        if self._in_message:
            self._message_frames += 1
        if up:
            if not self._in_message:
                self._in_message, self._message_start, self._message_frames = True, t, 1
                self._pauses, self._removed = [], []
                events.append(SigningStarted(t))
            if not self._sign:
                self._sign_start = t
                if self._rest_start is not None:
                    self._pauses.append((self._rest_start, t))
            self._rest_start = None
            self._rest = 0
            self._last_up = t
            self._sign.append(raw)
            if len(self._sign) >= MAX_SIGN_FRAMES:
                events.extend(self._close_sign(t))
        elif self._in_message:
            self._rest += 1
            if self._rest_start is None:
                self._rest_start = t
            if self._sign and self._rest >= REST_FRAMES:
                events.extend(self._close_sign(self._last_up))
            if self._rest >= MESSAGE_END_FRAMES:
                events.append(self._end_message(t))
        if self._in_message and self._message_frames >= MAX_SEGMENT_FRAMES:
            events.extend(self._close_sign(t))
            events.append(self._end_message(t))
        return events

    def _close_sign(self, end: float) -> list[Event]:
        frames, self._sign = self._sign, []
        if len(frames) < MIN_SIGN_FRAMES:
            self._removed.append((self._sign_start, end))
            return []
        return [Sign(np.stack(frames), self._sign_start, end)]

    def _end_message(self, t: float) -> MessageEnded:
        ended = MessageEnded(t, self._message_start, self._pauses, self._removed)
        self.reset()
        return ended
