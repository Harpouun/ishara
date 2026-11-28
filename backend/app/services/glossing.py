"""Hearing person's words to a closed-vocabulary sign list, plus words to fingerspell."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from app.config import PROMPT_GLOSS
from app.schemas.speech import GlossRequest, GlossResponse, GlossSign
from app.services.llm import (
    LLMLimits,
    LLMProvider,
    OutputRejectedError,
    generate_validated,
    neutralize_tags,
)
from app.services.prompts import PromptStore
from app.services.vocab import Vocabulary

MAX_GLOSS_SIGNS = 100
MAX_GLOSS_WORDS = 50
MAX_WORD_CHARS = 64


class GlossDraft(BaseModel):
    """What the LLM must return (api-contract.md, "LLM output schemas")."""

    model_config = ConfigDict(extra="forbid")

    signs: list[str]
    fingerspell: list[str]
    unknown: list[str]


class Glosser(Protocol):
    async def gloss(self, request: GlossRequest) -> GlossResponse: ...


def clip_url(base_url: str, gloss_id: str) -> str:
    return f"{base_url.rstrip('/')}/{gloss_id}.mp4"


class LLMGlosser:
    def __init__(
        self,
        provider: LLMProvider,
        prompts: PromptStore,
        vocab: Vocabulary,
        clips_base_url: str,
        limits: LLMLimits,
    ) -> None:
        self._provider = provider
        self._limits = limits
        self._prompts = prompts
        self._vocab = vocab
        self._clips_base_url = clips_base_url
        self._reference = f"<vocabulary>{vocab.as_prompt_reference()}</vocabulary>"

    async def gloss(self, request: GlossRequest) -> GlossResponse:
        text = request.text.strip()
        folded = text.casefold()
        data = (
            f"<context>{request.context}</context>\n"
            f"<language>{request.lang.value}</language>\n"
            f"<transcript>{neutralize_tags(text)}</transcript>"
        )

        def validate(draft: GlossDraft) -> None:
            outside = [g for g in draft.signs if g not in self._vocab]
            if outside:
                raise OutputRejectedError(
                    f"These gloss_id values are not in the vocabulary: {', '.join(outside[:10])}."
                    " Use only gloss_id values from <vocabulary>; put other words in"
                    " 'fingerspell' or 'unknown'."
                )
            if len(draft.signs) > MAX_GLOSS_SIGNS:
                raise OutputRejectedError(f"Return at most {MAX_GLOSS_SIGNS} signs.")
            for field in ("fingerspell", "unknown"):
                words = getattr(draft, field)
                if len(words) > MAX_GLOSS_WORDS:
                    raise OutputRejectedError(f"Return at most {MAX_GLOSS_WORDS} '{field}' words.")
                for word in words:
                    if not word.strip() or len(word) > MAX_WORD_CHARS:
                        raise OutputRejectedError(
                            f"Each '{field}' entry must be one word of 1 to {MAX_WORD_CHARS} chars."
                        )
                    # Never show the deaf person a word the hearing person did not say.
                    if word.strip().casefold() not in folded:
                        raise OutputRejectedError(
                            f"Every '{field}' entry must be copied from the transcript."
                        )

        draft = await generate_validated(
            provider=self._provider,
            prompts=self._prompts,
            prompt_name=PROMPT_GLOSS,
            reference=self._reference,
            data=data,
            output_model=GlossDraft,
            validate=validate,
            limits=self._limits,
        )
        return GlossResponse(
            text_display=text,
            signs=[
                GlossSign(
                    gloss=self._vocab.gloss(gloss_id),
                    gloss_id=gloss_id,
                    clip_url=clip_url(self._clips_base_url, gloss_id),
                )
                for gloss_id in draft.signs
            ],
            fingerspell=[word.strip() for word in draft.fingerspell],
            unknown=[word.strip() for word in draft.unknown],
        )
