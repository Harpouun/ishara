from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.errors import ApiError, ErrorCode
from app.schemas.speech import GlossRequest, GlossResponse
from app.schemas.translate import TranslateRequest, Translation
from tests.conftest import client_with, make_settings
from tests.contract import assert_error, assert_matches, example


def test_create_session(client: TestClient) -> None:
    response = client.post("/api/v1/sessions", json=example("sessions.request"))
    assert response.status_code == 201
    body = response.json()
    assert_matches("Session", body)
    assert datetime.fromisoformat(body["expires_at"]) > datetime.now(UTC)


def test_session_unknown_context(client: TestClient) -> None:
    response = client.post("/api/v1/sessions", json={"context": "zoo", "output_lang": "darija"})
    assert_error(response, "UNKNOWN_CONTEXT", 404)


def test_session_rejects_extra_fields(client: TestClient) -> None:
    body = {**example("sessions.request"), "room": "conv-mine"}
    assert_error(client.post("/api/v1/sessions", json=body), "VALIDATION_ERROR", 422)


def test_session_rate_limited(client: TestClient) -> None:
    statuses = [
        client.post("/api/v1/sessions", json=example("sessions.request")).status_code
        for _ in range(11)
    ]
    assert statuses[:10] == [201] * 10
    response = client.post("/api/v1/sessions", json=example("sessions.request"))
    assert_error(response, "RATE_LIMITED", 429)


def test_translate(client: TestClient) -> None:
    response = client.post("/api/v1/translate", json=example("translate.request"))
    assert response.status_code == 200
    assert_matches("Translation", response.json())


def test_translate_omits_unrequested_targets(client: TestClient) -> None:
    body = {**example("translate.request"), "targets": ["french"]}
    response = client.post("/api/v1/translate", json=body)
    assert response.status_code == 200
    assert set(response.json()) == {"french", "uncertain"}
    assert_matches("Translation", response.json())


def test_translate_rejects_repeated_targets(client: TestClient) -> None:
    body = {**example("translate.request"), "targets": ["french", "french"]}
    assert_error(client.post("/api/v1/translate", json=body), "VALIDATION_ERROR", 422)


def test_translate_rejects_too_many_signs(client: TestClient) -> None:
    body = example("translate.request")
    sign = body["recognition"]["signs"][0]
    oversized = {**body, "recognition": {**body["recognition"], "signs": [sign] * 201}}
    assert_error(client.post("/api/v1/translate", json=oversized), "VALIDATION_ERROR", 422)


class FailingTranslator:
    async def translate(self, request: TranslateRequest) -> Translation:
        raise ApiError(ErrorCode.LLM_FAILED, reason="test")


def test_translate_llm_failure_is_502() -> None:
    with client_with(make_settings(), translator=FailingTranslator()) as client:
        response = client.post("/api/v1/translate", json=example("translate.request"))
    assert_error(response, "LLM_FAILED", 502)


def test_gloss(client: TestClient) -> None:
    response = client.post("/api/v1/gloss", json=example("gloss.request"))
    assert response.status_code == 200
    assert_matches("GlossResponse", response.json())


def test_gloss_text_limit(client: TestClient) -> None:
    body = {**example("gloss.request"), "text": "a" * 1001}
    assert_error(client.post("/api/v1/gloss", json=body), "VALIDATION_ERROR", 422)


class CrashingGlosser:
    async def gloss(self, request: GlossRequest) -> GlossResponse:
        raise RuntimeError("secret transcript content")


def test_unexpected_failure_is_contract_500_without_details() -> None:
    with client_with(make_settings(), glosser=CrashingGlosser()) as client:
        response = client.post("/api/v1/gloss", json=example("gloss.request"))
    assert_error(response, "INTERNAL_ERROR", 500)
    assert "secret" not in response.text
