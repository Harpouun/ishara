import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from worker.agent import RoomSession, parse_dispatch
from worker.messages import ControlContext, ControlReset, parse_browser_message


def payload(message: object) -> bytes:
    return json.dumps(message).encode()


def test_control_reset_and_context_are_accepted(examples):
    reset = parse_browser_message(payload(examples["dc.control.reset"]["value"]))
    context = parse_browser_message(payload(examples["dc.control.context"]["value"]))
    assert isinstance(reset, ControlReset)
    assert isinstance(context, ControlContext)
    assert context.data.context == "hospital"


@pytest.mark.parametrize(
    "raw",
    [
        payload({"v": 1, "type": "control.shutdown", "data": {}}),
        payload({"v": 1, "type": "worker.ready", "data": {"model_version": "x"}}),
        payload({"v": 1, "type": "recognition.final", "data": {}}),
        payload({"v": 2, "type": "control.reset", "data": {}}),
        payload({"v": True, "type": "control.reset", "data": {}}),
        payload({"type": "control.reset", "data": {}}),
        payload({"v": 1, "type": "control.reset", "data": {"extra": 1}}),
        payload({"v": 1, "type": "control.context", "data": {"context": "../etc"}}),
        payload({"v": 1, "type": "control.context", "data": {}}),
        payload({"v": 1, "type": 7, "data": {}}),
        payload(["control.reset"]),
        b"not json",
        b"\xff\xfe",
        payload({"v": 1, "type": "control.reset", "data": {}, "pad": "x" * 5000}),
    ],
)
def test_everything_else_is_ignored(raw):
    assert parse_browser_message(raw) is None


def test_ignored_types_are_logged_without_content(caplog):
    caplog.set_level("INFO", logger="ishara.worker")
    parse_browser_message(payload({"v": 1, "type": "control.x\nforged line", "data": {}}))
    record = caplog.records[-1]
    assert record.type == "<invalid>"


class FakePipeline:
    def __init__(self) -> None:
        self.resets = 0

    async def reset(self) -> None:
        self.resets += 1


def session() -> RoomSession:
    room = SimpleNamespace(name="conv-test")
    recogniser = SimpleNamespace(model_version="test-0.0")
    return RoomSession(
        room=room, recogniser=recogniser, recognise_pool=None, context="pharmacy", min_fps=30
    )


def test_room_session_applies_control_messages(examples):
    s = session()
    pipeline = FakePipeline()
    s._pipeline = pipeline

    async def run() -> None:
        await s.handle_browser_data(payload(examples["dc.control.reset"]["value"]))
        await s.handle_browser_data(payload(examples["dc.control.context"]["value"]))
        await s.handle_browser_data(payload({"v": 1, "type": "control.unknown", "data": {}}))

    asyncio.run(run())
    assert pipeline.resets == 1
    assert s.context == "hospital"


def test_reset_without_a_stream_is_harmless(examples):
    s = session()
    asyncio.run(s.handle_browser_data(payload(examples["dc.control.reset"]["value"])))


def test_dispatch_metadata_is_validated():
    assert parse_dispatch('{"context": "pharmacy"}').context == "pharmacy"
    for bad in ("", "{}", '{"context": "Pharmacy!"}', '{"context": "pharmacy", "x": 1}'):
        with pytest.raises(ValidationError):
            parse_dispatch(bad)
    with pytest.raises(ValueError, match="too large"):
        parse_dispatch('{"context": "' + "a" * 2000 + '"}')
