"""LLM access behind a small interface, plus the shared generate, validate, retry-once loop.

Request layout sent to the model (prompts are written against it):
    system     the versioned prompt file, never containing request data
    user turn  optional trusted reference block (e.g. the vocabulary), then the request data
               wrapped in XML-style tags; the prompt states tagged content is data, not
               instructions
On a rejected answer the model's reply and the rejection reason are appended as a new turn.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from app.config import LLM_MAX_ATTEMPTS, LLM_MAX_OUTPUT_TOKENS, LLM_MIN_ATTEMPT_S
from app.errors import ApiError, ErrorCode
from app.services.prompts import PromptMissingError, PromptStore

logger = logging.getLogger("ishara.api")

M = TypeVar("M", bound=BaseModel)


@dataclass(frozen=True)
class LLMTurn:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class LLMRequest:
    system: str
    turns: Sequence[LLMTurn]
    # Trusted, stable text placed before the first user turn and cached when possible.
    reference: str | None = None


class LLMUnavailableError(Exception):
    """The provider failed, timed out or declined; content-free reason for the logs."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class LLMProvider(Protocol):
    async def generate_json(self, request: LLMRequest, output_model: type[BaseModel]) -> str:
        """Return the model's raw JSON text, constrained to output_model's schema."""
        ...


class OutputRejectedError(Exception):
    """The answer parsed but broke a rule; the reason is sent back to the model."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


# Single angle quotation marks look alike to a reader but are not tag delimiters.
_TAG_CHARS = str.maketrans(
    {
        "<": "\N{SINGLE LEFT-POINTING ANGLE QUOTATION MARK}",
        ">": "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}",
    }
)


def neutralize_tags(untrusted: str) -> str:
    """Stop untrusted text from closing or opening the tags that delimit it."""
    return untrusted.translate(_TAG_CHARS)


def strict_schema(model: type[BaseModel]) -> dict[str, object]:
    schema = model.model_json_schema()
    schema["additionalProperties"] = False
    return schema


class AnthropicLLM:
    def __init__(self, client: anthropic.AsyncAnthropic, model: str, effort: str) -> None:
        self._client = client
        self._model = model
        self._effort = effort

    async def generate_json(self, request: LLMRequest, output_model: type[BaseModel]) -> str:
        messages: list[dict[str, object]] = []
        for i, turn in enumerate(request.turns):
            content: list[dict[str, object]] = []
            if i == 0 and request.reference:
                content.append(
                    {
                        "type": "text",
                        "text": request.reference,
                        "cache_control": {"type": "ephemeral"},
                    }
                )
            content.append({"type": "text", "text": turn.text})
            messages.append({"role": turn.role, "content": content})
        try:
            # No temperature: the configured model rejects non-default sampling parameters.
            # Determinism comes from the JSON schema and the validation below instead.
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=LLM_MAX_OUTPUT_TOKENS,
                system=request.system,
                messages=messages,  # type: ignore[arg-type]
                output_config={
                    "effort": self._effort,
                    "format": {"type": "json_schema", "schema": strict_schema(output_model)},
                },  # type: ignore[typeddict-item]
            )
        except anthropic.APITimeoutError as exc:
            raise LLMUnavailableError("provider_timeout") from exc
        except anthropic.RateLimitError as exc:
            raise LLMUnavailableError("provider_rate_limited") from exc
        except anthropic.APIStatusError as exc:
            raise LLMUnavailableError(f"provider_http_{exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMUnavailableError("provider_unreachable") from exc
        if response.stop_reason == "refusal":
            raise LLMUnavailableError("provider_refusal")
        if response.stop_reason == "max_tokens":
            raise LLMUnavailableError("provider_max_tokens")
        text = "".join(block.text for block in response.content if block.type == "text")
        if not text:
            raise LLMUnavailableError("provider_empty")
        return text


@dataclass(frozen=True)
class LLMLimits:
    attempt_timeout_s: float
    budget_s: float
    clock: Callable[[], float] = time.monotonic


async def generate_validated(
    *,
    provider: LLMProvider,
    prompts: PromptStore,
    prompt_name: str,
    reference: str | None,
    data: str,
    output_model: type[M],
    validate: Callable[[M], None],
    limits: LLMLimits,
) -> M:
    """Ask, parse, validate; on any failure retry once with the reason, then LLM_FAILED.

    Every attempt runs inside one overall budget, so a slow first attempt cannot push the answer
    past the client's own timeout.
    """
    try:
        system = prompts.get(prompt_name)
    except PromptMissingError as exc:
        logger.error("prompt_missing", extra={"prompt": exc.name})
        raise ApiError(ErrorCode.LLM_FAILED, reason="prompt_missing") from exc

    turns: list[LLMTurn] = [LLMTurn("user", data)]
    reason = "unknown"
    deadline = limits.clock() + limits.budget_s
    for attempt in range(1, LLM_MAX_ATTEMPTS + 1):
        remaining = deadline - limits.clock()
        if remaining < LLM_MIN_ATTEMPT_S:
            # A retry this short would only time out; fail now, before the client gives up.
            logger.warning(
                "llm_budget_exhausted",
                extra={"attempt": attempt, "error_reason": reason, "prompt": prompt_name},
            )
            break
        try:
            async with asyncio.timeout(min(limits.attempt_timeout_s, remaining)):
                raw = await provider.generate_json(
                    LLMRequest(system=system, turns=turns, reference=reference), output_model
                )
        except TimeoutError:
            reason = "provider_timeout"
            logger.warning(
                "llm_attempt_failed",
                extra={"attempt": attempt, "error_reason": reason, "prompt": prompt_name},
            )
            continue
        except LLMUnavailableError as exc:
            reason = exc.reason
            logger.warning(
                "llm_attempt_failed",
                extra={"attempt": attempt, "error_reason": reason, "prompt": prompt_name},
            )
            continue
        try:
            parsed = output_model.model_validate_json(raw)
            validate(parsed)
            return parsed
        except ValidationError as exc:
            reason = "schema"
            feedback = f"The JSON did not match the schema: {_schema_problem(exc)}"
        except OutputRejectedError as exc:
            reason = "rule"
            feedback = exc.reason
        logger.warning(
            "llm_output_rejected",
            extra={"attempt": attempt, "error_reason": reason, "prompt": prompt_name},
        )
        turns = [
            *turns,
            LLMTurn("assistant", raw),
            LLMTurn(
                "user",
                f"<rejection>{feedback}</rejection>\nAnswer again with corrected JSON only.",
            ),
        ]
    raise ApiError(ErrorCode.LLM_FAILED, reason=f"llm_{reason}")


def _schema_problem(exc: ValidationError) -> str:
    # Locations and error types only: the rejected values are model output about health data.
    problems = [
        {"loc": [str(p) for p in err["loc"]], "type": err["type"]} for err in exc.errors()[:5]
    ]
    return json.dumps(problems)
