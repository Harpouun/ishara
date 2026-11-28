from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import jwt
import pytest

from app.config import LIVEKIT_MAX_PARTICIPANTS, LIVEKIT_TOKEN_TTL
from app.errors import ApiError, ErrorCode
from app.schemas.sessions import SessionCreate
from app.services.livekit import LiveKitSessions, participant_token
from tests.contract import assert_matches

KEY, SECRET = "APIkey", "secret-that-is-long-enough-for-hs256-signing"


def test_token_has_minimum_grants() -> None:
    now = datetime.now(UTC)
    token, expires_at = participant_token(
        api_key=KEY, api_secret=SECRET, room="conv-x", identity="counter-1", now=now
    )
    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    video = claims["video"]
    assert video["roomJoin"] is True
    assert video["room"] == "conv-x"
    assert video["canPublishSources"] == ["camera", "microphone"]
    assert video["canSubscribe"] is False
    for admin_grant in ("roomAdmin", "roomCreate", "roomList", "roomRecord"):
        assert not video.get(admin_grant)
    assert claims["sub"] == "counter-1"
    assert claims["exp"] - claims["nbf"] == LIVEKIT_TOKEN_TTL.total_seconds()
    assert expires_at == now + LIVEKIT_TOKEN_TTL


class FakeLiveKit:
    def __init__(self, *, fail_dispatch: bool = False) -> None:
        self.rooms: list = []
        self.dispatches: list = []
        self.deleted: list = []
        self.fail_dispatch = fail_dispatch
        self.room = SimpleNamespace(create_room=self._create, delete_room=self._delete)
        self.agent_dispatch = SimpleNamespace(create_dispatch=self._dispatch)

    async def _create(self, req):
        self.rooms.append(req)

    async def _delete(self, req):
        self.deleted.append(req.room)

    async def _dispatch(self, req):
        if self.fail_dispatch:
            raise ConnectionError("down")
        self.dispatches.append(req)


def sessions(fake: FakeLiveKit) -> LiveKitSessions:
    return LiveKitSessions(
        fake,  # type: ignore[arg-type]
        livekit_url="wss://ishara-dev.livekit.cloud",
        api_key=KEY,
        api_secret=SECRET,
        agent_name="ishara-worker",
        timeout_s=1.0,
    )


def test_create_session_creates_room_and_dispatches_worker() -> None:
    fake = FakeLiveKit()
    request = SessionCreate(context="pharmacy", output_lang="darija")
    session = asyncio.run(sessions(fake).create_session(request))
    assert_matches("Session", json.loads(session.model_dump_json()))
    room = fake.rooms[0]
    assert room.name == session.room
    assert room.max_participants == LIVEKIT_MAX_PARTICIPANTS
    dispatch = fake.dispatches[0]
    assert dispatch.room == session.room
    assert dispatch.agent_name == "ishara-worker"
    assert json.loads(dispatch.metadata) == {"context": "pharmacy"}


def test_each_session_gets_its_own_room() -> None:
    fake = FakeLiveKit()
    request = SessionCreate(context="pharmacy", output_lang="darija")
    first = asyncio.run(sessions(fake).create_session(request))
    second = asyncio.run(sessions(fake).create_session(request))
    assert first.room != second.room


def test_dispatch_failure_cleans_up_room() -> None:
    fake = FakeLiveKit(fail_dispatch=True)
    with pytest.raises(ApiError) as exc:
        asyncio.run(
            sessions(fake).create_session(SessionCreate(context="bank", output_lang="french"))
        )
    assert exc.value.code is ErrorCode.LIVEKIT_FAILED
    assert fake.deleted == [fake.rooms[0].name]
