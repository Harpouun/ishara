"""One LiveKit room per conversation, a minimum-grant participant token, worker dispatch."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Protocol

from livekit import api

from app.config import (
    LIVEKIT_EMPTY_TIMEOUT_S,
    LIVEKIT_MAX_PARTICIPANTS,
    LIVEKIT_PARTICIPANT_PREFIX,
    LIVEKIT_PUBLISH_SOURCES,
    LIVEKIT_ROOM_PREFIX,
    LIVEKIT_SESSION_PREFIX,
    LIVEKIT_TOKEN_TTL,
)
from app.errors import ApiError, ErrorCode
from app.schemas.sessions import Session, SessionCreate

logger = logging.getLogger("ishara.api")


class SessionProvider(Protocol):
    async def create_session(self, request: SessionCreate) -> Session: ...


def participant_token(
    *, api_key: str, api_secret: str, room: str, identity: str, now: datetime
) -> tuple[str, datetime]:
    """Join one room, publish camera and mic, exchange data-channel messages. Nothing else."""
    grants = api.VideoGrants(
        room_join=True,
        room=room,
        can_publish=True,
        can_publish_sources=list(LIVEKIT_PUBLISH_SOURCES),
        # control.* messages to the worker; the worker's messages arrive regardless.
        can_publish_data=True,
        # Counter mode runs both people on one device, so no remote track is ever needed.
        can_subscribe=False,
        can_update_own_metadata=False,
        room_create=False,
        room_list=False,
        room_record=False,
        room_admin=False,
    )
    token = (
        api.AccessToken(api_key, api_secret)
        .with_identity(identity)
        .with_ttl(LIVEKIT_TOKEN_TTL)
        .with_grants(grants)
        .to_jwt()
    )
    return token, now + LIVEKIT_TOKEN_TTL


class LiveKitSessions:
    def __init__(
        self,
        client: api.LiveKitAPI,
        *,
        livekit_url: str,
        api_key: str,
        api_secret: str,
        agent_name: str,
        timeout_s: float,
    ) -> None:
        self._client = client
        self._livekit_url = livekit_url
        self._api_key = api_key
        self._api_secret = api_secret
        self._agent_name = agent_name
        self._timeout_s = timeout_s

    async def create_session(self, request: SessionCreate) -> Session:
        conversation = uuid.uuid4()
        room = f"{LIVEKIT_ROOM_PREFIX}{conversation}"
        session_id = f"{LIVEKIT_SESSION_PREFIX}{conversation.hex}"
        try:
            async with asyncio.timeout(self._timeout_s):
                await self._client.room.create_room(
                    api.CreateRoomRequest(
                        name=room,
                        empty_timeout=LIVEKIT_EMPTY_TIMEOUT_S,
                        max_participants=LIVEKIT_MAX_PARTICIPANTS,
                    )
                )
        except Exception as exc:
            raise ApiError(ErrorCode.LIVEKIT_FAILED, reason="create_room") from exc

        try:
            async with asyncio.timeout(self._timeout_s):
                await self._client.agent_dispatch.create_dispatch(
                    api.CreateAgentDispatchRequest(
                        agent_name=self._agent_name,
                        room=room,
                        # The worker needs the starting context; nothing secret or personal.
                        metadata=json.dumps({"context": request.context}),
                    )
                )
        except Exception as exc:
            await self._delete_room(room)
            raise ApiError(ErrorCode.LIVEKIT_FAILED, reason="dispatch") from exc

        token, expires_at = participant_token(
            api_key=self._api_key,
            api_secret=self._api_secret,
            room=room,
            identity=f"{LIVEKIT_PARTICIPANT_PREFIX}{conversation.hex}",
            now=datetime.now(UTC),
        )
        return Session(
            session_id=session_id,
            livekit_url=self._livekit_url,
            token=token,
            room=room,
            expires_at=expires_at,
        )

    async def _delete_room(self, room: str) -> None:
        try:
            async with asyncio.timeout(self._timeout_s):
                await self._client.room.delete_room(api.DeleteRoomRequest(room=room))
        except Exception as exc:
            # The room still expires through empty_timeout; record it and keep the
            # original LIVEKIT_FAILED for the client.
            logger.warning(
                "livekit_room_cleanup_failed",
                extra={"room": room, "exc_type": type(exc).__name__},
            )
