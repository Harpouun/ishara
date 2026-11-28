"""The closed sign vocabulary (vocab.json) deployed with the recogniser.

Expected shape, one entry per model output index:
    [{"index": 0, "gloss_id": "blank", "gloss": "<blank>"},
     {"index": 1, "gloss_id": "fs", "gloss": "<fs>"},
     {"index": 2, "gloss_id": "pain", "gloss": "ألم"}, ...]
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import httpx
from pydantic import TypeAdapter

from app.config import VOCAB_FIRST_SIGN_INDEX
from app.schemas.common import ContractModel, Gloss, GlossId


class VocabEntry(ContractModel):
    index: int
    gloss_id: GlossId
    gloss: Gloss


_entries = TypeAdapter(list[VocabEntry])


@dataclass(frozen=True)
class Vocabulary:
    """Signs only: the blank and false-start tokens are never valid output."""

    signs: dict[str, VocabEntry]

    @classmethod
    def from_entries(cls, entries: list[VocabEntry]) -> Vocabulary:
        if [entry.index for entry in entries] != list(range(len(entries))):
            raise ValueError("vocab.json indices must run 0..n-1 in order")
        signs = {e.gloss_id: e for e in entries if e.index >= VOCAB_FIRST_SIGN_INDEX}
        if len(signs) != len(entries) - VOCAB_FIRST_SIGN_INDEX:
            raise ValueError("vocab.json gloss_id values must be unique")
        if not signs:
            raise ValueError("vocab.json has no signs")
        return cls(signs=signs)

    @classmethod
    def from_json(cls, raw: bytes) -> Vocabulary:
        return cls.from_entries(_entries.validate_json(raw))

    def __contains__(self, gloss_id: object) -> bool:
        return gloss_id in self.signs

    def gloss(self, gloss_id: str) -> str:
        return self.signs[gloss_id].gloss

    def as_prompt_reference(self) -> str:
        """Stable JSON listing of allowed signs, given to the LLM as trusted reference data."""
        listing = [{"gloss_id": e.gloss_id, "gloss": e.gloss} for e in self.signs.values()]
        return json.dumps(listing, ensure_ascii=False, separators=(",", ":"))


async def fetch_vocabulary(client: httpx.AsyncClient, url: str, timeout_s: float) -> Vocabulary:
    response = await client.get(url, timeout=timeout_s)
    response.raise_for_status()
    return Vocabulary.from_json(response.content)
