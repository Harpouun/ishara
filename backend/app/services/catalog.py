"""Contexts and phrase grids, loaded from app/data once at startup and validated."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter

from app.errors import ApiError, ErrorCode
from app.schemas.catalog import Context, Phrase

_contexts = TypeAdapter(list[Context])
_phrases = TypeAdapter(list[Phrase])


@dataclass(frozen=True)
class Catalog:
    contexts: tuple[Context, ...]
    phrases: dict[str, tuple[Phrase, ...]]

    @classmethod
    def load(cls, data_dir: Path) -> Catalog:
        contexts = tuple(_contexts.validate_json((data_dir / "contexts.json").read_bytes()))
        phrases: dict[str, tuple[Phrase, ...]] = {}
        for context in contexts:
            path = data_dir / "phrases" / f"{context.id}.json"
            items = tuple(_phrases.validate_json(path.read_bytes()))
            ids = [item.id for item in items]
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate phrase id in {path.name}")
            phrases[context.id] = items
        return cls(contexts=contexts, phrases=phrases)

    def require_context(self, context_id: str) -> None:
        if context_id not in self.phrases:
            raise ApiError(ErrorCode.UNKNOWN_CONTEXT)

    def phrases_for(self, context_id: str) -> tuple[Phrase, ...]:
        self.require_context(context_id)
        return self.phrases[context_id]
