"""Health, contexts and phrases."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import StringConstraints

from app.schemas.common import ContextId, ContractModel, LocalizedText, PhraseId

Icon = Annotated[str, StringConstraints(max_length=32)]
PhraseText = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class Health(ContractModel):
    status: Literal["ok"]
    version: str
    model_version: str | None


class Context(ContractModel):
    id: ContextId
    label: LocalizedText
    icon: Icon


class Phrase(ContractModel):
    id: PhraseId
    icon: Icon
    darija: PhraseText
    arabic: PhraseText
    french: PhraseText
