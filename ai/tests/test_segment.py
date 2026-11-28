import numpy as np

from helpers import frame
from ishara.config import MESSAGE_END_FRAMES, MIN_SIGN_FRAMES, REST_FRAMES
from ishara.features.layout import LEFT_HAND_START
from ishara.segment import MessageEnded, PauseSegmenter, Sign, SigningStarted, hands_up

FPS = 30.0


def run(pattern: list[tuple[bool, int]]):
    rng = np.random.default_rng(0)
    seg, events, i = PauseSegmenter(), [], 0
    for up, n in pattern:
        for _ in range(n):
            events += seg.push(frame(up, rng), i / FPS)
            i += 1
    return events


def test_hands_up_uses_pose_wrist_when_hand_model_drops_out():
    raw = frame(True, np.random.default_rng(0))
    raw[LEFT_HAND_START:] = np.nan  # both hand models lost (sign next to the face)
    assert hands_up(raw)
    assert not hands_up(frame(False, np.random.default_rng(0)))


def test_empty_frame_is_hands_down_without_warnings():
    import warnings

    from ishara.features import K

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert not hands_up(np.full((K, 3), np.nan, np.float32))


def test_two_signs_with_short_pause_then_message_end():
    events = run([(False, 5), (True, 20), (False, REST_FRAMES + 2), (True, 15), (False, MESSAGE_END_FRAMES + 1)])
    kinds = [type(e) for e in events]
    assert kinds == [SigningStarted, Sign, Sign, MessageEnded]
    first, second, end = events[1], events[2], events[3]
    assert len(first.raw) == 20 and len(second.raw) == 15
    assert first.end_s < second.start_s
    assert len(end.pauses) == 1 and end.removed == []


def test_brief_dip_does_not_split_a_sign():
    events = run([(True, 12), (False, REST_FRAMES - 3), (True, 12), (False, MESSAGE_END_FRAMES + 1)])
    signs = [e for e in events if isinstance(e, Sign)]
    assert len(signs) == 1


def test_too_short_piece_is_removed_not_recognised():
    events = run([(True, MIN_SIGN_FRAMES - 3), (False, MESSAGE_END_FRAMES + 1)])
    assert not [e for e in events if isinstance(e, Sign)]
    end = events[-1]
    assert isinstance(end, MessageEnded) and len(end.removed) == 1
