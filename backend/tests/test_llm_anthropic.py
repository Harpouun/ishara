from __future__ import annotations

import asyncio
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.services.llm import AnthropicLLM, LLMRequest, LLMTurn, LLMUnavailableError
from app.services.translation import TranslationDraft


class FakeMessages:
    def __init__(self, result: object) -> None:
        self.result = result
        self.kwargs: dict = {}

    async def create(self, **kwargs):
        self.kwargs = kwargs
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def reply(text: str, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)]
    )


def call(result: object, reference: str | None = None) -> tuple[str, dict]:
    messages = FakeMessages(result)
    llm = AnthropicLLM(SimpleNamespace(messages=messages), "claude-haiku-5-5", "low")  # type: ignore[arg-type]
    request = LLMRequest(
        system="sys", turns=[LLMTurn("user", "<signs>[]</signs>")], reference=reference
    )
    text = asyncio.run(llm.generate_json(request, TranslationDraft))
    return text, messages.kwargs


def test_request_shape() -> None:
    text, kwargs = call(reply('{"ok": 1}'), reference="<vocabulary>[]</vocabulary>")
    assert text == '{"ok": 1}'
    assert kwargs["model"] == "claude-haiku-5-5"
    assert kwargs["system"] == "sys"
    assert "temperature" not in kwargs
    fmt = kwargs["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["schema"]["additionalProperties"] is False
    assert kwargs["output_config"]["effort"] == "low"
    first = kwargs["messages"][0]["content"]
    assert first[0]["cache_control"] == {"type": "ephemeral"}
    assert first[1]["text"] == "<signs>[]</signs>"


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (reply("{}", stop_reason="refusal"), "provider_refusal"),
        (reply("{", stop_reason="max_tokens"), "provider_max_tokens"),
        (reply(""), "provider_empty"),
        (
            anthropic.APITimeoutError(request=httpx.Request("POST", "https://api.anthropic.com")),
            "provider_timeout",
        ),
    ],
)
def test_failures_are_unavailable(result: object, reason: str) -> None:
    with pytest.raises(LLMUnavailableError) as exc:
        call(result)
    assert exc.value.reason == reason
