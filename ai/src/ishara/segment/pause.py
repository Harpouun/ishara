"""Pause segmenter: one sign = hands up until a short hands-down pause; one message ends after a long pause.

Chosen over sliding-window and motion-minimum segmentation (ADR-011). On chained clips of an unseen signer
(ishara.eval_segmentation) a 0.33 s hands-down pause gives the right number of signs 98% of the time and a 28% sign
error rate; without a pause, 47%.
"""

from dataclasses import dataclass, field

import numpy as np

from ishara.config import (
    MAX_SEGMENT_FRAMES,
    MAX_SIGN_S,
    MESSAGE_END_S,
    MIN_SIGN_S,
    REST_LINE_ASPECT,
    REST_LINE_SHOULDER_WIDTHS,
    REST_S,
)
from ishara.features.layout import (
    LEFT_HAND_START,
    POSE_LEFT_SHOULDER,
    POSE_LEFT_WRIST,
    POSE_RIGHT_SHOULDER,
    POSE_RIGHT_WRIST,
    RIGHT_HAND_START,
)


def hands_up(raw: np.ndarray, aspect: float = REST_LINE_ASPECT) -> bool:
    """True when a wrist is above the rest line. Pose wrists back up the hand model, which drops out near the face.

    aspect: width / height of the upright frame. Coordinates are fractions of frame width (x) and height (y), so the
    shoulder width (x) is rescaled before it measures a vertical distance. Without this, a portrait phone frame puts
    the line about 2.5 shoulder widths down instead of 0.8, below the frame, and hands never count as down."""
    shoulders = raw[[POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER]]
    if not np.isfinite(shoulders[:, :2]).all():  # nobody in view, or the pose model lost the body
        return not np.isnan(raw[LEFT_HAND_START:]).all()
    shoulder_y = shoulders[:, 1].mean()
    width = abs(shoulders[0, 0] - shoulders[1, 0])
    if width <= 0:
        return not np.isnan(raw[LEFT_HAND_START:]).all()
    line = shoulder_y + REST_LINE_SHOULDER_WIDTHS * width * aspect / REST_LINE_ASPECT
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
    """Feed one raw frame (K, 3) at a time with its capture time in seconds. Thresholds are durations, so the
    result does not depend on the camera frame rate; the frame bound only caps memory (contract: 1024 per message)."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._in_message = False
        self._message_start = 0.0
        self._message_frames = 0
        self._sign: list[np.ndarray] = []
        self._sign_start = 0.0
        self._last_up = 0.0
        self._rest_start: float | None = None
        self._pauses: list[tuple[float, float]] = []
        self._removed: list[tuple[float, float]] = []

    def push(self, raw: np.ndarray, t: float, aspect: float = REST_LINE_ASPECT) -> list[Event]:
        """aspect: width / height of the upright frame this raw frame came from (see hands_up)."""
        events: list[Event] = []
        up = hands_up(raw, aspect)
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
            self._last_up = t
            self._sign.append(raw)
            if t - self._sign_start >= MAX_SIGN_S:
                events.extend(self._close_sign(t))
        elif self._in_message:
            if self._rest_start is None:
                self._rest_start = t
            down_for = t - self._last_up
            if self._sign and down_for >= REST_S:
                events.extend(self._close_sign(self._last_up))
            if down_for >= MESSAGE_END_S:
                events.append(self._end_message(t))
        if self._in_message and self._message_frames >= MAX_SEGMENT_FRAMES:
            events.extend(self._close_sign(t))
            events.append(self._end_message(t))
        return events

    def _close_sign(self, end: float) -> list[Event]:
        frames, self._sign = self._sign, []
        if end - self._sign_start < MIN_SIGN_S:
            self._removed.append((self._sign_start, end))
            return []
        return [Sign(np.stack(frames), self._sign_start, end)]

    def _end_message(self, t: float) -> MessageEnded:
        ended = MessageEnded(t, self._message_start, self._pauses, self._removed)
        self.reset()
        return ended
