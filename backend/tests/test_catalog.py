from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.catalog import Catalog
from tests.conftest import ORIGIN, make_settings
from tests.contract import assert_error, assert_matches, example


def test_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert_matches("Health", response.json())


def test_contexts_match_contract(client: TestClient) -> None:
    response = client.get("/api/v1/contexts")
    assert response.status_code == 200
    assert_matches("ContextList", response.json())
    assert response.json() == example("contexts.response")


def test_every_context_has_a_phrase_grid(client: TestClient, catalog: Catalog) -> None:
    for context in catalog.contexts:
        response = client.get(f"/api/v1/phrases/{context.id}")
        assert response.status_code == 200
        assert_matches("PhraseList", response.json())
        assert response.json(), context.id


def test_phrases_include_contract_examples(client: TestClient) -> None:
    served = {p["id"]: p for p in client.get("/api/v1/phrases/pharmacy").json()}
    for phrase in example("phrases.response"):
        if phrase["id"] in served:
            assert served[phrase["id"]] == phrase


def test_unknown_context(client: TestClient) -> None:
    assert_error(client.get("/api/v1/phrases/zoo"), "UNKNOWN_CONTEXT", 404)


def test_malformed_context(client: TestClient) -> None:
    assert_error(client.get("/api/v1/phrases/Pharmacy"), "VALIDATION_ERROR", 422)


def test_unknown_route_uses_error_format(client: TestClient) -> None:
    assert_error(client.get("/api/v1/nothing"), "VALIDATION_ERROR", 404)


def test_security_headers(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Origin": ORIGIN})
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert response.headers["x-request-id"].startswith("req_")


def test_cors_rejects_other_origins(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_docs_disabled_in_prod() -> None:
    settings = make_settings(
        app_env="prod",
        mock_providers=False,
        livekit_url="wss://x.livekit.cloud",
        livekit_api_key="k",
        livekit_api_secret="s",
        livekit_agent_name="ishara-worker",
        anthropic_api_key="a",
        elevenlabs_api_key="e",
        elevenlabs_voice_darija="v1",
        elevenlabs_voice_arabic="v2",
        elevenlabs_voice_french="v3",
        azure_speech_key="z",
        azure_speech_region="westeurope",
        clips_base_url="https://clips.example/clips",
        vocab_url="https://clips.example/models/vocab.json",
    )
    assert not settings.docs_enabled
