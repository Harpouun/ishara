"""POST /tts, POST /asr and POST /gloss."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, StringConstraints

from app.schemas.common import (
    ContextId,
    ContractModel,
    Gloss,
    GlossId,
    OutputLang,
    Probability,
    SpeechLang,
)

ShortWord = Annotated[str, StringConstraints(max_length=64)]
MAX_TRANSCRIPT_CHARS = 2000


class TtsRequest(ContractModel):
    text: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    lang: OutputLang


class AsrResponse(ContractModel):
    text: Annotated[str, StringConstraints(max_length=MAX_TRANSCRIPT_CHARS)]
    lang: SpeechLang
    confidence: Probability


class GlossRequest(ContractModel):
    text: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    lang: SpeechLang
    context: ContextId


class GlossSign(ContractModel):
    gloss: Gloss
    gloss_id: GlossId
    clip_url: Annotated[str, StringConstraints(pattern=r"^https://")]


class GlossResponse(ContractModel):
    text_display: Annotated[str, StringConstraints(max_length=1000)]
    signs: Annotated[list[GlossSign], Field(max_length=100)]
    fingerspell: Annotated[list[ShortWord], Field(max_length=50)]
    unknown: Annotated[list[ShortWord], Field(max_length=50)]
