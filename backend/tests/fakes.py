"""Test doubles for the LLM layer."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from app.config import PROMPT_GLOSS, PROMPT_TRANSLATE
from app.services.llm import LLMLimits, LLMRequest, LLMUnavailableError
from app.services.prompts import PromptStore


class ScriptedLLM:
    """Returns the scripted answers in order; an exception in the script is raised instead."""

    def __init__(self, answers: Sequence[object]) -> None:
        self._answers = list(answers)
        self.requests: list[LLMRequest] = []

    async def generate_json(self, request: LLMRequest, output_model: type[BaseModel]) -> str:
        self.requests.append(request)
        answer = self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)


LIMITS = LLMLimits(attempt_timeout_s=10.0, budget_s=12.0)


def unavailable() -> LLMUnavailableError:
    return LLMUnavailableError("provider_timeout")


def prompt_store(tmp_path: Path) -> PromptStore:
    for name in (PROMPT_TRANSLATE, PROMPT_GLOSS):
        (tmp_path / f"{name}.md").write_text(f"system prompt {name}", encoding="utf-8")
    return PromptStore(tmp_path)
