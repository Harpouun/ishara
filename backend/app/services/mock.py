"""Mock providers (APP_ENV=local, MOCK_PROVIDERS=1) serving contracts/examples.json.

Lets the front end build against the contract before any provider key exists.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

from app.config import LIVEKIT_TOKEN_TTL
from app.schemas.common import OutputLang, SpeechLang
from app.schemas.sessions import Session, SessionCreate
from app.schemas.speech import AsrResponse, GlossRequest, GlossResponse
from app.schemas.translate import TranslateRequest, Translation
from app.services.stt import AudioClip

# One silent MPEG-1 Layer III frame (128 kbps, 44.1 kHz): a 4-byte header and a zero payload
# decode as silence, so the client's audio pipeline runs end to end without a TTS key.
_MP3_FRAME_HEADER = bytes.fromhex("fffb9064")
_MP3_FRAME_BYTES = 417
_MP3_SILENT_FRAMES = 20
SILENT_MP3 = (_MP3_FRAME_HEADER + bytes(_MP3_FRAME_BYTES - len(_MP3_FRAME_HEADER))) * (
    _MP3_SILENT_FRAMES
)


class ContractExamples:
    def __init__(self, contracts_dir: Path) -> None:
        raw = json.loads((contracts_dir / "examples.json").read_text(encoding="utf-8"))
        self._values = {name: entry["value"] for name, entry in raw.items() if "value" in entry}

    def response(self, operation: str) -> object:
        return self._values[f"{operation}.response"]


class MockSessions:
    def __init__(self, examples: ContractExamples) -> None:
        self._session = Session.model_validate(examples.response("sessions"))

    async def create_session(self, request: SessionCreate) -> Session:
        # A fresh expiry so clients that check it do not treat the example as expired.
        return self._session.model_copy(
            update={"expires_at": datetime.now(UTC) + LIVEKIT_TOKEN_TTL}
        )


class MockTranslator:
    def __init__(self, examples: ContractExamples) -> None:
        self._translation = Translation.model_validate(examples.response("translate"))

    async def translate(self, request: TranslateRequest) -> Translation:
        requested = {lang.value for lang in request.targets}
        omitted = {lang.value: None for lang in OutputLang if lang.value not in requested}
        return self._translation.model_copy(update=omitted)


class MockGlosser:
    def __init__(self, examples: ContractExamples) -> None:
        self._gloss = GlossResponse.model_validate(examples.response("gloss"))

    async def gloss(self, request: GlossRequest) -> GlossResponse:
        return self._gloss


class MockSTT:
    def __init__(self, examples: ContractExamples) -> None:
        self._asr = AsrResponse.model_validate(examples.response("asr"))

    async def transcribe(self, clip: AudioClip, lang: SpeechLang) -> AsrResponse:
        return self._asr


class MockTTS:
    async def synthesize(self, text: str, lang: OutputLang) -> AsyncIterator[bytes]:
        return _single(SILENT_MP3)


async def _single(chunk: bytes) -> AsyncIterator[bytes]:
    yield chunk
