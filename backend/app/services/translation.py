"""Confirmed signs to Darija, MSA and French, without adding anything that was not signed."""

from __future__ import annotations

import json
import re
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from app.config import PROMPT_TRANSLATE
from app.errors import ApiError, ErrorCode
from app.schemas.common import OutputLang
from app.schemas.translate import MAX_TRANSLATION_CHARS, TranslateRequest, Translation
from app.services.llm import LLMLimits, LLMProvider, OutputRejectedError, generate_validated
from app.services.prompts import PromptStore
from app.services.vocab import Vocabulary

# Arabic-Indic and Extended Arabic-Indic digits, mapped to ASCII before comparing numbers.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_NUMBER = re.compile(r"\d+")


class TranslationDraft(BaseModel):
    """What the LLM must return (api-contract.md, "LLM output schemas")."""

    model_config = ConfigDict(extra="forbid")

    darija: str
    arabic: str
    french: str
    uncertain: list[str]


class Translator(Protocol):
    async def translate(self, request: TranslateRequest) -> Translation: ...


def numbers_in(text: str) -> set[str]:
    return {match.lstrip("0") or "0" for match in _NUMBER.findall(text.translate(_DIGITS))}


class LLMTranslator:
    def __init__(
        self, provider: LLMProvider, prompts: PromptStore, vocab: Vocabulary, limits: LLMLimits
    ) -> None:
        self._provider = provider
        self._limits = limits
        self._prompts = prompts
        self._vocab = vocab

    async def translate(self, request: TranslateRequest) -> Translation:
        signs = request.recognition.signs
        if not signs:
            raise ApiError(
                ErrorCode.VALIDATION_ERROR,
                "There are no confirmed signs to translate.",
                reason="no_signs",
            )
        unknown = [s.index for s in signs if s.gloss_id not in self._vocab]
        if unknown:
            raise ApiError(
                ErrorCode.VALIDATION_ERROR,
                "A confirmed sign is not in the vocabulary.",
                reason="unknown_gloss",
            )

        # Gloss text comes from our vocabulary, not the request, so the client cannot smuggle
        # instructions into the prompt through a gloss label.
        ordered = [
            {
                "position": position,
                "gloss_id": sign.gloss_id,
                "gloss": self._vocab.gloss(sign.gloss_id),
                "uncertain": sign.uncertain,
            }
            for position, sign in enumerate(signs)
        ]
        signed_ids = {sign.gloss_id for sign in signs}
        signed_numbers = set().union(
            *(numbers_in(f"{s['gloss_id']} {s['gloss']}") for s in ordered)
        )
        targets = list(request.targets)
        data = (
            f"<context>{request.context}</context>\n"
            f"<signs>{json.dumps(ordered, ensure_ascii=False, separators=(',', ':'))}</signs>"
        )

        def validate(draft: TranslationDraft) -> None:
            for lang in targets:
                text = getattr(draft, lang.value).strip()
                if not text:
                    raise OutputRejectedError(f"The {lang.value} sentence is empty.")
                if len(text) > MAX_TRANSLATION_CHARS:
                    raise OutputRejectedError(
                        f"The {lang.value} sentence is longer than "
                        f"{MAX_TRANSLATION_CHARS} characters."
                    )
                invented = numbers_in(text) - signed_numbers
                if invented:
                    raise OutputRejectedError(
                        f"The {lang.value} sentence contains numbers that were not signed: "
                        f"{', '.join(sorted(invented))}. Use only numbers present in the signs."
                    )
            extra = [g for g in draft.uncertain if g not in signed_ids]
            if extra:
                raise OutputRejectedError(
                    "'uncertain' may only list gloss_id values from the signs."
                )

        draft = await generate_validated(
            provider=self._provider,
            prompts=self._prompts,
            prompt_name=PROMPT_TRANSLATE,
            reference=None,
            data=data,
            output_model=TranslationDraft,
            validate=validate,
            limits=self._limits,
        )
        return build_translation(draft, targets)


def build_translation(draft: TranslationDraft, targets: list[OutputLang]) -> Translation:
    texts = {lang.value: getattr(draft, lang.value).strip() for lang in targets}
    return Translation(**texts, uncertain=list(dict.fromkeys(draft.uncertain)))
