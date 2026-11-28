"""Builds the provider set for the configured mode and owns the outbound clients."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass

import anthropic
import httpx
from livekit import api

from app.config import Settings
from app.schemas.common import OutputLang
from app.services.catalog import Catalog
from app.services.glossing import Glosser, LLMGlosser
from app.services.livekit import LiveKitSessions, SessionProvider
from app.services.llm import AnthropicLLM, LLMLimits
from app.services.mock import (
    ContractExamples,
    MockGlosser,
    MockSessions,
    MockSTT,
    MockTranslator,
    MockTTS,
)
from app.services.prompts import PromptStore
from app.services.stt import AzureSTT, STTProvider
from app.services.translation import LLMTranslator, Translator
from app.services.tts import ElevenLabsTTS, TTSProvider
from app.services.vocab import fetch_vocabulary


@dataclass(frozen=True)
class Services:
    catalog: Catalog
    sessions: SessionProvider
    translator: Translator
    glosser: Glosser
    stt: STTProvider
    tts: TTSProvider
    model_version: str | None


def _secret(value: object) -> str:
    # Settings validation guarantees every real-provider value is present.
    return value.get_secret_value()  # type: ignore[attr-defined]


@asynccontextmanager
async def build_services(settings: Settings) -> AsyncIterator[Services]:
    catalog = Catalog.load(settings.data_dir)
    if settings.mock_providers:
        examples = ContractExamples(settings.contracts_dir)
        yield Services(
            catalog=catalog,
            sessions=MockSessions(examples),
            translator=MockTranslator(examples),
            glosser=MockGlosser(examples),
            stt=MockSTT(examples),
            tts=MockTTS(),
            model_version=settings.model_version,
        )
        return

    async with AsyncExitStack() as stack:
        http = await stack.enter_async_context(httpx.AsyncClient(follow_redirects=False))
        livekit_api = api.LiveKitAPI(
            url=str(settings.livekit_url).replace("wss://", "https://", 1),
            api_key=_secret(settings.livekit_api_key),
            api_secret=_secret(settings.livekit_api_secret),
        )
        stack.push_async_callback(livekit_api.aclose)
        llm_client = anthropic.AsyncAnthropic(
            api_key=_secret(settings.anthropic_api_key),
            timeout=settings.llm_timeout_s,
            # Retries are ours (one, with the rejection reason); SDK retries would blow the budget.
            max_retries=0,
        )
        stack.push_async_callback(llm_client.close)

        # Fail closed: without the deployed vocabulary no gloss can be validated.
        vocab = await fetch_vocabulary(http, str(settings.vocab_url), settings.vocab_timeout_s)
        prompts = PromptStore(settings.prompts_dir)
        llm = AnthropicLLM(llm_client, settings.llm_model, settings.llm_effort)
        limits = LLMLimits(attempt_timeout_s=settings.llm_timeout_s, budget_s=settings.llm_budget_s)

        yield Services(
            catalog=catalog,
            sessions=LiveKitSessions(
                livekit_api,
                livekit_url=str(settings.livekit_url),
                api_key=_secret(settings.livekit_api_key),
                api_secret=_secret(settings.livekit_api_secret),
                agent_name=str(settings.livekit_agent_name),
                timeout_s=settings.livekit_timeout_s,
            ),
            translator=LLMTranslator(llm, prompts, vocab, limits),
            glosser=LLMGlosser(llm, prompts, vocab, str(settings.clips_base_url), limits),
            stt=AzureSTT(
                http,
                key=_secret(settings.azure_speech_key),
                region=str(settings.azure_speech_region),
                timeout_s=settings.stt_timeout_s,
            ),
            tts=ElevenLabsTTS(
                http,
                api_key=_secret(settings.elevenlabs_api_key),
                model=settings.elevenlabs_model,
                voices={
                    OutputLang.darija: str(settings.elevenlabs_voice_darija),
                    OutputLang.arabic: str(settings.elevenlabs_voice_arabic),
                    OutputLang.french: str(settings.elevenlabs_voice_french),
                },
                timeout_s=settings.tts_timeout_s,
            ),
            model_version=settings.model_version,
        )
