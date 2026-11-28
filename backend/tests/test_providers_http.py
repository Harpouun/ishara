"""Azure Speech and ElevenLabs over HTTP, mocked with respx."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
import respx

from app.errors import ApiError, ErrorCode
from app.schemas.common import OutputLang, SpeechLang
from app.services.stt import AudioClip, AudioFormat, AzureSTT, sniff_audio
from app.services.tts import ElevenLabsTTS
from app.services.vocab import Vocabulary, fetch_vocabulary
from tests.contract import assert_matches

STT_URL = "https://westeurope.api.cognitive.microsoft.com/speechtotext/transcriptions:transcribe"
TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/voice-fr/stream"
CLIP = AudioClip(data=b"\x1a\x45\xdf\xa3" + bytes(64), format=AudioFormat.webm)


def transcribe(clip: AudioClip = CLIP):
    async def go():
        async with httpx.AsyncClient() as client:
            stt = AzureSTT(client, key="k", region="westeurope", timeout_s=1.0)
            return await stt.transcribe(clip, SpeechLang.ar_ma)

    return asyncio.run(go())


@respx.mock
def test_stt_happy_path() -> None:
    route = respx.post(STT_URL).respond(
        json={
            "durationMilliseconds": 4000,
            "combinedPhrases": [{"text": "خود جوج حبات"}],
            "phrases": [
                {"text": "خود", "confidence": 0.9, "durationMilliseconds": 3000},
                {"text": "جوج حبات", "confidence": 0.5, "durationMilliseconds": 1000},
            ],
        }
    )
    result = transcribe()
    assert_matches("AsrResponse", result.model_dump(mode="json"))
    assert result.text == "خود جوج حبات"
    assert result.confidence == pytest.approx(0.8)
    request = route.calls.last.request
    assert request.headers["Ocp-Apim-Subscription-Key"] == "k"
    assert b'"locales": ["ar-MA"]' in request.content


@respx.mock
def test_stt_empty_transcript_is_asr_failed() -> None:
    respx.post(STT_URL).respond(json={"durationMilliseconds": 900, "combinedPhrases": []})
    with pytest.raises(ApiError) as exc:
        transcribe()
    assert exc.value.code is ErrorCode.ASR_FAILED


@respx.mock
def test_stt_provider_error_hides_details() -> None:
    respx.post(STT_URL).respond(401, json={"error": "bad key k"})
    with pytest.raises(ApiError) as exc:
        transcribe()
    assert exc.value.code is ErrorCode.ASR_FAILED
    assert "key" not in exc.value.message


@respx.mock
def test_stt_timeout() -> None:
    respx.post(STT_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ApiError) as exc:
        transcribe()
    assert exc.value.reason == "provider_timeout"


@respx.mock
def test_stt_audio_over_30_seconds() -> None:
    respx.post(STT_URL).respond(
        json={"durationMilliseconds": 31000, "combinedPhrases": [{"text": "x"}]}
    )
    with pytest.raises(ApiError) as exc:
        transcribe()
    assert exc.value.code is ErrorCode.PAYLOAD_TOO_LARGE


def test_sniff_audio() -> None:
    assert sniff_audio(b"OggS" + bytes(10)) is AudioFormat.ogg
    assert sniff_audio(b"RIFF\0\0\0\0WAVEfmt ") is AudioFormat.wav
    assert sniff_audio(b"RIFF\0\0\0\0AVI ") is None
    assert sniff_audio(b"\xff\xfb") is None


def synthesize() -> bytes:
    async def go():
        async with httpx.AsyncClient() as client:
            tts = ElevenLabsTTS(
                client,
                api_key="e",
                model="eleven_multilingual_v2",
                voices={OutputLang.french: "voice-fr"},
                timeout_s=1.0,
            )
            stream = await tts.synthesize("Bonjour", OutputLang.french)
            return b"".join([chunk async for chunk in stream])

    return asyncio.run(go())


@respx.mock
def test_tts_streams_audio() -> None:
    route = respx.post(TTS_URL).respond(content=b"\xff\xfbAUDIO")
    assert synthesize() == b"\xff\xfbAUDIO"
    request = route.calls.last.request
    assert request.headers["xi-api-key"] == "e"
    assert json.loads(request.content) == {"text": "Bonjour", "model_id": "eleven_multilingual_v2"}


@respx.mock
def test_tts_provider_error_before_streaming() -> None:
    respx.post(TTS_URL).respond(429)
    with pytest.raises(ApiError) as exc:
        synthesize()
    assert exc.value.code is ErrorCode.TTS_FAILED
    assert exc.value.reason == "provider_http_429"


VOCAB_URL = "https://isharaclips.blob.core.windows.net/models/vocab.json"


@respx.mock
def test_vocabulary_fetch() -> None:
    entries = [
        {"index": 0, "gloss_id": "blank", "gloss": "<blank>"},
        {"index": 1, "gloss_id": "fs", "gloss": "<fs>"},
        {"index": 2, "gloss_id": "pain", "gloss": "ألم"},
    ]
    respx.get(VOCAB_URL).respond(json=entries)

    async def go() -> Vocabulary:
        async with httpx.AsyncClient() as client:
            return await fetch_vocabulary(client, VOCAB_URL, 1.0)

    vocab = asyncio.run(go())
    assert "pain" in vocab
    assert "blank" not in vocab


def test_vocabulary_rejects_gaps_and_duplicates() -> None:
    with pytest.raises(ValueError, match="indices"):
        Vocabulary.from_json(
            b'[{"index": 0, "gloss_id": "a", "gloss": "a"},'
            b' {"index": 2, "gloss_id": "b", "gloss": "b"}]'
        )
    rows = [{"index": i, "gloss_id": g, "gloss": g} for i, g in enumerate(["a", "b", "c", "c"])]
    with pytest.raises(ValueError, match="unique"):
        Vocabulary.from_json(json.dumps(rows).encode())
