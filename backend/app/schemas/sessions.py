"""POST /sessions."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import StringConstraints

from app.schemas.common import ContextId, ContractModel, OutputLang


class SessionCreate(ContractModel):
    context: ContextId
    output_lang: OutputLang


class Session(ContractModel):
    session_id: Annotated[str, StringConstraints(max_length=64)]
    livekit_url: Annotated[str, StringConstraints(pattern=r"^wss://")]
    token: Annotated[str, StringConstraints(max_length=4096)]
    room: Annotated[str, StringConstraints(pattern=r"^conv-[0-9a-f-]{36}$")]
    expires_at: datetime
