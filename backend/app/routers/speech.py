"""POST /asr (speech to text) and POST /tts (text to speech)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from app.config import ASR_MAX_AUDIO_BYTES
from app.errors import ApiError, ErrorCode
from app.multipart import parse_form
from app.ratelimit import asr_limit, limiter, tts_limit
from app.routers.deps import ServicesDep
from app.schemas.common import SpeechLang
from app.schemas.speech import AsrResponse, TtsRequest
from app.services.stt import AudioClip, sniff_audio

router = APIRouter()


@router.post("/asr", response_model=AsrResponse)
@limiter.limit(asr_limit)
async def transcribe(request: Request, services: ServicesDep) -> AsrResponse:
    form = parse_form(request.headers.get("content-type", ""), await request.body())
    audio = form.get("audio")
    raw_lang = form.get("lang")
    if not audio:
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Field 'audio' is required.", reason="no_audio")
    if raw_lang is None:
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Field 'lang' is required.", reason="no_lang")
    try:
        lang = SpeechLang(raw_lang.decode("utf-8").strip())
    except (UnicodeDecodeError, ValueError, ValidationError) as exc:
        raise ApiError(
            ErrorCode.VALIDATION_ERROR, "Field 'lang' is invalid.", reason="bad_lang"
        ) from exc
    if len(audio) > ASR_MAX_AUDIO_BYTES:
        raise ApiError(ErrorCode.PAYLOAD_TOO_LARGE, "Audio is larger than 2 MB.")
    audio_format = sniff_audio(audio)
    if audio_format is None:
        raise ApiError(ErrorCode.UNSUPPORTED_MEDIA, reason="unknown_audio_format")
    return await services.stt.transcribe(AudioClip(data=audio, format=audio_format), lang)


@router.post("/tts", response_class=StreamingResponse)
@limiter.limit(tts_limit)
async def synthesize(
    request: Request, body: TtsRequest, services: ServicesDep
) -> StreamingResponse:
    stream = await services.tts.synthesize(body.text, body.lang)
    return StreamingResponse(stream, media_type="audio/mpeg")
