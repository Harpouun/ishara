import numpy as np

from helpers import frame
from ishara.config import MESSAGE_END_S, MIN_SIGN_S, REST_LINE_ASPECT, REST_S
from ishara.features.layout import (
    LEFT_HAND_START,
    POSE_LEFT_SHOULDER,
    POSE_LEFT_WRIST,
    POSE_RIGHT_SHOULDER,
    POSE_RIGHT_WRIST,
)
from ishara.segment import MessageEnded, PauseSegmenter, Sign, SigningStarted, hands_up

FPS = 30.0


def frames(seconds: float, fps: float = FPS) -> int:
    return int(np.ceil(seconds * fps))


def run(pattern: list[tuple[bool, float]], fps: float = FPS):
    """pattern: (hands up?, seconds)."""
    rng = np.random.default_rng(0)
    seg, events, i = PauseSegmenter(), [], 0
    for up, seconds in pattern:
        for _ in range(frames(seconds, fps)):
            events += seg.push(frame(up, rng), i / fps)
            i += 1
    return events


def test_hands_up_uses_pose_wrist_when_hand_model_drops_out():
    raw = frame(True, np.random.default_rng(0))
    raw[LEFT_HAND_START:] = np.nan  # both hand models lost (sign next to the face)
    assert hands_up(raw)
    assert not hands_up(frame(False, np.random.default_rng(0)))


def wrists_below_shoulders(shoulder_widths: float, aspect: float) -> np.ndarray:
    """Shoulders 0.4 of the frame width apart; both wrists this many shoulder widths below them, measured in pixels
    of a frame with this width / height."""
    raw = frame(False, np.random.default_rng(0))
    raw[LEFT_HAND_START:] = np.nan
    raw[POSE_LEFT_SHOULDER, :2] = (0.7, 0.3)
    raw[POSE_RIGHT_SHOULDER, :2] = (0.3, 0.3)
    raw[[POSE_LEFT_WRIST, POSE_RIGHT_WRIST], 1] = 0.3 + shoulder_widths * 0.4 * aspect
    return raw


def test_rest_line_is_at_the_same_body_height_in_portrait_and_landscape():
    portrait = 9 / 16
    # A wrist one shoulder width below the shoulders is resting in either orientation.
    assert not hands_up(wrists_below_shoulders(1.0, portrait), portrait)
    assert not hands_up(wrists_below_shoulders(1.0, REST_LINE_ASPECT), REST_LINE_ASPECT)
    # Half a shoulder width below is signing in either orientation.
    assert hands_up(wrists_below_shoulders(0.5, portrait), portrait)
    assert hands_up(wrists_below_shoulders(0.5, REST_LINE_ASPECT), REST_LINE_ASPECT)


def test_rest_line_defaults_to_the_calibration_aspect():
    raw = wrists_below_shoulders(1.0, REST_LINE_ASPECT)
    assert hands_up(raw) == hands_up(raw, REST_LINE_ASPECT)


def test_empty_frame_is_hands_down_without_warnings():
    import warnings

    from ishara.features import K

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert not hands_up(np.full((K, 3), np.nan, np.float32))


def test_two_signs_with_short_pause_then_message_end():
    events = run([(False, 0.2), (True, 0.7), (False, REST_S + 0.1), (True, 0.5), (False, MESSAGE_END_S + 0.1)])
    kinds = [type(e) for e in events]
    assert kinds == [SigningStarted, Sign, Sign, MessageEnded]
    first, second, end = events[1], events[2], events[3]
    assert len(first.raw) == frames(0.7) and len(second.raw) == frames(0.5)
    assert first.end_s < second.start_s
    assert len(end.pauses) == 1 and end.removed == []


def test_brief_dip_does_not_split_a_sign():
    events = run([(True, 0.4), (False, REST_S / 2), (True, 0.4), (False, MESSAGE_END_S + 0.1)])
    signs = [e for e in events if isinstance(e, Sign)]
    assert len(signs) == 1


def test_too_short_piece_is_removed_not_recognised():
    events = run([(True, MIN_SIGN_S / 2), (False, MESSAGE_END_S + 0.1)])
    assert not [e for e in events if isinstance(e, Sign)]
    end = events[-1]
    assert isinstance(end, MessageEnded) and len(end.removed) == 1


def test_same_segments_at_20_and_30_fps():
    pattern = [(False, 0.2), (True, 0.7), (False, REST_S + 0.1), (True, 0.5), (False, MESSAGE_END_S + 0.1)]
    for fps in (20.0, 30.0):
        events = run(pattern, fps)
        assert [type(e) for e in events] == [SigningStarted, Sign, Sign, MessageEnded]
        signs = [e for e in events if isinstance(e, Sign)]
        assert abs((signs[1].start_s - signs[0].end_s) - (REST_S + 0.1)) < 2 / fps
