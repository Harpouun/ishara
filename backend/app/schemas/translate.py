"""POST /translate and the recognition JSON it carries."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from app.schemas.common import (
    ContextId,
    ContractModel,
    Gloss,
    GlossId,
    OutputLang,
    Probability,
    Seconds,
)

MAX_SIGNS = 200
MAX_TRANSLATION_CHARS = 1000
TranslationText = Annotated[str, StringConstraints(max_length=MAX_TRANSLATION_CHARS)]


class Alternative(ContractModel):
    gloss: Gloss
    gloss_id: GlossId
    p: Probability


class RecognizedSign(ContractModel):
    index: Annotated[int, Field(ge=0)]
    gloss: Gloss
    gloss_id: GlossId
    start_s: Seconds
    end_s: Seconds
    confidence: Probability
    uncertain: bool
    alternatives: Annotated[list[Alternative], Field(max_length=3)]


class RemovedSpan(ContractModel):
    start_s: Seconds
    end_s: Seconds
    reason: Literal["false_start", "repetition", "no_sign"]


class Pause(ContractModel):
    start_s: Seconds
    end_s: Seconds


class Recognition(ContractModel):
    segment_id: Annotated[str, StringConstraints(max_length=32)]
    duration_s: Annotated[float, Field(ge=0, le=40)]
    model_version: Annotated[str, StringConstraints(max_length=48)]
    signs: Annotated[list[RecognizedSign], Field(max_length=MAX_SIGNS)]
    removed: Annotated[list[RemovedSpan], Field(max_length=MAX_SIGNS)]
    pauses: Annotated[list[Pause], Field(max_length=MAX_SIGNS)]


class TranslateRequest(ContractModel):
    recognition: Recognition
    context: ContextId
    targets: Annotated[list[OutputLang], Field(min_length=1, max_length=3)]

    @field_validator("targets")
    @classmethod
    def _unique(cls, targets: list[OutputLang]) -> list[OutputLang]:
        if len(set(targets)) != len(targets):
            raise ValueError("targets must not repeat")
        return targets


class Translation(ContractModel):
    """One field per requested target; targets not requested are omitted."""

    darija: TranslationText | None = None
    arabic: TranslationText | None = None
    french: TranslationText | None = None
    uncertain: Annotated[list[GlossId], Field(max_length=MAX_SIGNS)]
