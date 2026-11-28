"""The contract error format and the handlers that guarantee every failure uses it."""

from __future__ import annotations

from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.observability import current_request_id


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    UNSUPPORTED_MEDIA = "UNSUPPORTED_MEDIA"
    RATE_LIMITED = "RATE_LIMITED"
    UNKNOWN_CONTEXT = "UNKNOWN_CONTEXT"
    ASR_FAILED = "ASR_FAILED"
    LLM_FAILED = "LLM_FAILED"
    TTS_FAILED = "TTS_FAILED"
    LIVEKIT_FAILED = "LIVEKIT_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.PAYLOAD_TOO_LARGE: 413,
    ErrorCode.UNSUPPORTED_MEDIA: 415,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.UNKNOWN_CONTEXT: 404,
    ErrorCode.ASR_FAILED: 502,
    ErrorCode.LLM_FAILED: 502,
    ErrorCode.TTS_FAILED: 502,
    ErrorCode.LIVEKIT_FAILED: 502,
    ErrorCode.INTERNAL_ERROR: 500,
}

# Fixed client-facing messages: provider text never reaches the client.
DEFAULT_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.VALIDATION_ERROR: "The request is not valid.",
    ErrorCode.PAYLOAD_TOO_LARGE: "The request is too large.",
    ErrorCode.UNSUPPORTED_MEDIA: "Audio must be webm, ogg or wav.",
    ErrorCode.RATE_LIMITED: "Too many requests. Please wait a moment.",
    ErrorCode.UNKNOWN_CONTEXT: "This context does not exist.",
    ErrorCode.ASR_FAILED: "Speech could not be transcribed. Try again or type the message.",
    ErrorCode.LLM_FAILED: "Translation is unavailable right now.",
    ErrorCode.TTS_FAILED: "Voice is unavailable right now. The text is still shown.",
    ErrorCode.LIVEKIT_FAILED: "The conversation could not be started. Please try again.",
    ErrorCode.INTERNAL_ERROR: "Something went wrong. Please try again.",
}


class ApiError(Exception):
    """A failure the client should see, already mapped to a contract code."""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        status: int | None = None,
        reason: str | None = None,
    ) -> None:
        self.code = code
        self.message = message or DEFAULT_MESSAGES[code]
        self.status = status or STATUS_BY_CODE[code]
        # Internal, content-free cause for the logs (e.g. "provider_timeout").
        self.reason = reason
        super().__init__(code.value)


def error_response(code: ErrorCode, message: str, status: int) -> JSONResponse:
    body = {"error": {"code": code.value, "message": message, "request_id": current_request_id()}}
    return JSONResponse(status_code=status, content=body)


def _record(request: Request, code: ErrorCode, reason: str | None) -> None:
    request.state.error_code = code.value
    request.state.error_reason = reason


async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
    _record(request, exc.code, exc.reason)
    return error_response(exc.code, exc.message, exc.status)


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    _record(request, ErrorCode.VALIDATION_ERROR, "request_validation")
    errors = exc.errors()
    # Name the field only: the rejected input may be a transcript.
    location = ".".join(str(part) for part in errors[0]["loc"][1:]) if errors else ""
    message = (
        f"Field '{location}' is invalid."
        if location
        else DEFAULT_MESSAGES[ErrorCode.VALIDATION_ERROR]
    )
    return error_response(ErrorCode.VALIDATION_ERROR, message, 422)


async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    # Unknown routes and methods: the contract has no dedicated code, so they are reported as
    # invalid requests while keeping the HTTP status that describes them.
    _record(request, ErrorCode.VALIDATION_ERROR, f"http_{exc.status_code}")
    message = (
        "Unknown route."
        if exc.status_code in (404, 405)
        else DEFAULT_MESSAGES[ErrorCode.VALIDATION_ERROR]
    )
    return error_response(ErrorCode.VALIDATION_ERROR, message, exc.status_code)


async def _rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    _record(request, ErrorCode.RATE_LIMITED, "rate_limit")
    return error_response(ErrorCode.RATE_LIMITED, DEFAULT_MESSAGES[ErrorCode.RATE_LIMITED], 429)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation_error)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _http_error)  # type: ignore[arg-type]
    app.add_exception_handler(RateLimitExceeded, _rate_limited)  # type: ignore[arg-type]
