"""Versioned system prompts from app/prompts/<name>_v<N>.md (owned by the AI lead)."""

from __future__ import annotations

from pathlib import Path


class PromptMissingError(Exception):
    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(name)


class PromptStore:
    def __init__(self, prompts_dir: Path) -> None:
        self._dir = prompts_dir
        self._cache: dict[str, str] = {}

    def get(self, name: str) -> str:
        if name not in self._cache:
            path = self._dir / f"{name}.md"
            if not path.is_file():
                raise PromptMissingError(name)
            text = path.read_text(encoding="utf-8").strip()
            if not text:
                raise PromptMissingError(name)
            self._cache[name] = text
        return self._cache[name]
