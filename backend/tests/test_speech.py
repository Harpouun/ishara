from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import ASR_MAX_AUDIO_BYTES
from tests.contract import assert_error, assert_matches, example

WEBM = b"\x1a\x45\xdf\xa3" + bytes(200)
WAV = b"RIFF" + bytes(4) + b"WAVE" + bytes(200)


def post_audio(client: TestClient, audio: bytes, lang: str | None = "ar-MA"):
    data = {"lang": lang} if lang is not None else {}
    return client.post(
        "/api/v1/asr", files={"audio": ("clip", audio, "application/octet-stream")}, data=data
    )


def test_asr_webm(client: TestClient) -> None:
    response = post_audio(client, WEBM)
    assert response.status_code == 200
    assert_matches("AsrResponse", response.json())


def test_asr_wav(client: TestClient) -> None:
    assert post_audio(client, WAV).status_code == 200


def test_asr_sniffs_bytes_not_declared_type(client: TestClient) -> None:
    response = client.post(
        "/api/v1/asr",
        files={"audio": ("clip.webm", b"ID3" + bytes(200), "audio/webm")},
        data={"lang": "ar-MA"},
    )
    assert_error(response, "UNSUPPORTED_MEDIA", 415)


def test_asr_requires_lang(client: TestClient) -> None:
    assert_error(post_audio(client, WEBM, lang=None), "VALIDATION_ERROR", 422)


def test_asr_rejects_unknown_lang(client: TestClient) -> None:
    assert_error(post_audio(client, WEBM, lang="en-US"), "VALIDATION_ERROR", 422)


def test_asr_requires_multipart(client: TestClient) -> None:
    response = client.post("/api/v1/asr", json={"audio": "x", "lang": "ar-MA"})
    assert_error(response, "VALIDATION_ERROR", 422)


def test_asr_audio_over_2mb(client: TestClient) -> None:
    assert_error(post_audio(client, WEBM + bytes(ASR_MAX_AUDIO_BYTES)), "PAYLOAD_TOO_LARGE", 413)


def test_body_over_limit_without_content_length(client: TestClient) -> None:
    def chunks():
        for _ in range(5):
            yield b"x" * 100_000

    response = client.post(
        "/api/v1/gloss", content=chunks(), headers={"content-type": "application/json"}
    )
    assert_error(response, "PAYLOAD_TOO_LARGE", 413)


def test_tts_streams_mp3(client: TestClient) -> None:
    response = client.post("/api/v1/tts", json=example("tts.request"))
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content.startswith(b"\xff\xfb")


def test_tts_text_limit(client: TestClient) -> None:
    response = client.post("/api/v1/tts", json={"text": "a" * 501, "lang": "darija"})
    assert_error(response, "VALIDATION_ERROR", 422)
