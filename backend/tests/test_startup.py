"""The real-provider wiring starts without network access except the vocabulary fetch."""

from __future__ import annotations

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings

VOCAB_URL = "https://isharaclips.blob.core.windows.net/models/vocab.json"
VOCAB = [
    {"index": 0, "gloss_id": "blank", "gloss": "<blank>"},
    {"index": 1, "gloss_id": "fs", "gloss": "<fs>"},
    {"index": 2, "gloss_id": "pain", "gloss": "ألم"},
]


def real_settings():
    return make_settings(
        app_env="dev",
        mock_providers=False,
        model_version="isolated-a-0.1",
        livekit_url="wss://ishara-dev.livekit.cloud",
        livekit_api_key="key",
        livekit_api_secret="secret",
        livekit_agent_name="ishara-worker",
        anthropic_api_key="sk-test",
        elevenlabs_api_key="el",
        elevenlabs_voice_darija="v1",
        elevenlabs_voice_arabic="v2",
        elevenlabs_voice_french="v3",
        azure_speech_key="az",
        azure_speech_region="westeurope",
        clips_base_url="https://isharaclips.blob.core.windows.net/clips",
        vocab_url=VOCAB_URL,
    )


@respx.mock
def test_real_mode_starts() -> None:
    respx.get(VOCAB_URL).respond(json=VOCAB)
    with TestClient(create_app(real_settings())) as client:
        health = client.get("/api/v1/health").json()
    assert health["model_version"] == "isolated-a-0.1"


@respx.mock
def test_real_mode_refuses_to_start_without_vocabulary() -> None:
    respx.get(VOCAB_URL).mock(side_effect=httpx.ConnectError("unreachable"))
    with pytest.raises(httpx.ConnectError), TestClient(create_app(real_settings())):
        pass
