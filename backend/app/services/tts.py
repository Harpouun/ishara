"""Text to speech through ElevenLabs, streamed to the client as MP3."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Protocol

import httpx

from app.config import ELEVENLABS_BASE_URL, ELEVENLABS_OUTPUT_FORMAT
from app.errors import ApiError, ErrorCode
from app.schemas.common import OutputLang

logger = logging.getLogger("ishara.api")


class TTSProvider(Protocol):
    async def synthesize(self, text: str, lang: OutputLang) -> AsyncIterator[bytes]:
        """Start synthesis; raises ApiError before the first byte if the provider fails."""
        ...


class ElevenLabsTTS:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        api_key: str,
        model: str,
        voices: dict[OutputLang, str],
        timeout_s: float,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._model = model
        self._voices = voices
        self._timeout_s = timeout_s

    async def synthesize(self, text: str, lang: OutputLang) -> AsyncIterator[bytes]:
        request = self._client.build_request(
            "POST",
            f"{ELEVENLABS_BASE_URL}/v1/text-to-speech/{self._voices[lang]}/stream",
            params={"output_format": ELEVENLABS_OUTPUT_FORMAT},
            headers={"xi-api-key": self._api_key, "accept": "audio/mpeg"},
            json={"text": text, "model_id": self._model},
            timeout=self._timeout_s,
        )
        try:
            response = await self._client.send(request, stream=True)
        except httpx.TimeoutException as exc:
            raise ApiError(ErrorCode.TTS_FAILED, reason="provider_timeout") from exc
        except httpx.HTTPError as exc:
            raise ApiError(ErrorCode.TTS_FAILED, reason="provider_unreachable") from exc
        if response.status_code != httpx.codes.OK:
            await response.aclose()
            raise ApiError(ErrorCode.TTS_FAILED, reason=f"provider_http_{response.status_code}")
        return _relay(response)


async def _relay(response: httpx.Response) -> AsyncIterator[bytes]:
    try:
        async for chunk in response.aiter_bytes():
            yield chunk
    except httpx.HTTPError as exc:
        # Headers are already sent, so the status cannot change; the client sees a cut stream
        # and keeps showing the text (text before voice).
        logger.warning(
            "tts_stream_interrupted",
            extra={"error_code": ErrorCode.TTS_FAILED.value, "exc_type": type(exc).__name__},
        )
        raise
    finally:
        await response.aclose()
