"""Speech to text through Azure AI Speech fast transcription.

Fast transcription is used over the short-audio REST API because it accepts webm/opus, which is
what Chromium's MediaRecorder produces. Audio is sent from memory and never written anywhere.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

import httpx
from pydantic import BaseModel, ValidationError

from app.config import ASR_MAX_AUDIO_SECONDS, AZURE_STT_API_VERSION
from app.errors import ApiError, ErrorCode
from app.schemas.common import SpeechLang
from app.schemas.speech import MAX_TRANSCRIPT_CHARS, AsrResponse

WEBM_MAGIC = b"\x1a\x45\xdf\xa3"
OGG_MAGIC = b"OggS"
RIFF_MAGIC = b"RIFF"
WAVE_MAGIC = b"WAVE"
MS_PER_SECOND = 1000


class AudioFormat(StrEnum):
    webm = "audio/webm"
    ogg = "audio/ogg"
    wav = "audio/wav"


def sniff_audio(audio: bytes) -> AudioFormat | None:
    """Decide the format from the bytes, never from the client's declared content type."""
    if audio.startswith(WEBM_MAGIC):
        return AudioFormat.webm
    if audio.startswith(OGG_MAGIC):
        return AudioFormat.ogg
    if audio.startswith(RIFF_MAGIC) and audio[8:12] == WAVE_MAGIC:
        return AudioFormat.wav
    return None


@dataclass(frozen=True)
class AudioClip:
    data: bytes
    format: AudioFormat


class STTProvider(Protocol):
    async def transcribe(self, clip: AudioClip, lang: SpeechLang) -> AsrResponse: ...


# Field names follow Azure's camelCase response.
class _Phrase(BaseModel):
    text: str = ""
    confidence: float = 0.0
    durationMilliseconds: int = 0


class _CombinedPhrase(BaseModel):
    text: str = ""


class _FastTranscription(BaseModel):
    durationMilliseconds: int = 0
    combinedPhrases: list[_CombinedPhrase] = []
    phrases: list[_Phrase] = []


class AzureSTT:
    def __init__(self, client: httpx.AsyncClient, *, key: str, region: str, timeout_s: float):
        self._client = client
        self._key = key
        self._url = (
            f"https://{region}.api.cognitive.microsoft.com/speechtotext/transcriptions:transcribe"
        )
        self._timeout_s = timeout_s

    async def transcribe(self, clip: AudioClip, lang: SpeechLang) -> AsrResponse:
        definition = json.dumps({"locales": [lang.value]})
        try:
            response = await self._client.post(
                self._url,
                params={"api-version": AZURE_STT_API_VERSION},
                headers={"Ocp-Apim-Subscription-Key": self._key},
                files={
                    "audio": ("audio", clip.data, clip.format.value),
                    "definition": (None, definition, "application/json"),
                },
                timeout=self._timeout_s,
            )
        except httpx.TimeoutException as exc:
            raise ApiError(ErrorCode.ASR_FAILED, reason="provider_timeout") from exc
        except httpx.HTTPError as exc:
            raise ApiError(ErrorCode.ASR_FAILED, reason="provider_unreachable") from exc
        if response.status_code != httpx.codes.OK:
            raise ApiError(ErrorCode.ASR_FAILED, reason=f"provider_http_{response.status_code}")
        try:
            result = _FastTranscription.model_validate_json(response.content)
        except ValidationError as exc:
            raise ApiError(ErrorCode.ASR_FAILED, reason="provider_payload") from exc

        if result.durationMilliseconds > ASR_MAX_AUDIO_SECONDS * MS_PER_SECOND:
            raise ApiError(ErrorCode.PAYLOAD_TOO_LARGE, "Audio is longer than 30 seconds.")
        text = " ".join(p.text.strip() for p in result.combinedPhrases if p.text.strip())
        if not text:
            raise ApiError(ErrorCode.ASR_FAILED, reason="empty_transcript")
        if len(text) > MAX_TRANSCRIPT_CHARS:
            raise ApiError(ErrorCode.ASR_FAILED, reason="transcript_too_long")
        return AsrResponse(text=text, lang=lang, confidence=weighted_confidence(result.phrases))


def weighted_confidence(phrases: list[_Phrase]) -> float:
    """Duration-weighted mean, so a long confident phrase outweighs a short mumble."""
    total = sum(p.durationMilliseconds for p in phrases)
    if not phrases:
        return 0.0
    if total == 0:
        score = sum(p.confidence for p in phrases) / len(phrases)
    else:
        score = sum(p.confidence * p.durationMilliseconds for p in phrases) / total
    return min(max(score, 0.0), 1.0)
