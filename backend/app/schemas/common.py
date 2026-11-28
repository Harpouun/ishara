"""Shared types from contracts/openapi.json components.schemas."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ContextId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z_]{1,31}$")]
GlossId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,48}$")]
PhraseId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,48}$")]
Gloss = Annotated[str, StringConstraints(max_length=64)]
Probability = Annotated[float, Field(ge=0, le=1)]
Seconds = Annotated[float, Field(ge=0)]


class OutputLang(StrEnum):
    darija = "darija"
    arabic = "arabic"
    french = "french"


class SpeechLang(StrEnum):
    ar_ma = "ar-MA"
    fr_fr = "fr-FR"


class ContractModel(BaseModel):
    """additionalProperties: false, as every contract object declares."""

    model_config = ConfigDict(extra="forbid")


class LocalizedText(ContractModel):
    darija: Annotated[str, StringConstraints(max_length=200)]
    arabic: Annotated[str, StringConstraints(max_length=200)]
    french: Annotated[str, StringConstraints(max_length=200)]
