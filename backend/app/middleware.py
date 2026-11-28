"""ASGI middleware: request ids, access logs, security headers, body limits, last-resort errors.

Pure ASGI rather than BaseHTTPMiddleware so streamed responses (/tts) pass through untouched
and request bodies can be capped while they arrive.
"""

from __future__ import annotations

import logging
import time
import traceback

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import (
    API_PREFIX,
    ASR_MAX_AUDIO_BYTES,
    ASR_MULTIPART_OVERHEAD_BYTES,
    MAX_BODY_BYTES,
)
from app.errors import DEFAULT_MESSAGES, ErrorCode, error_response
from app.observability import new_request_id, set_request_id

logger = logging.getLogger("ishara.api")

SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    # Responses can carry health information; no shared or browser HTTP cache may keep them.
    (b"cache-control", b"no-store"),
)
REQUEST_ID_HEADER = b"x-request-id"
ASR_PATH = f"{API_PREFIX}/asr"


def body_limit_for(path: str) -> int:
    if path == ASR_PATH:
        return ASR_MAX_AUDIO_BYTES + ASR_MULTIPART_OVERHEAD_BYTES
    return MAX_BODY_BYTES


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = new_request_id()
        set_request_id(request_id)
        state = scope.setdefault("state", {})
        started = time.perf_counter()
        status = 500
        response_started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                headers = list(message.get("headers", []))
                headers.append((REQUEST_ID_HEADER, request_id.encode()))
                headers.extend(SECURITY_HEADERS)
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception as exc:
            state["error_code"] = ErrorCode.INTERNAL_ERROR.value
            state["error_reason"] = "unhandled_exception"
            # File and line only: exception messages can carry request content.
            frames = [f"{f.filename}:{f.lineno}" for f in traceback.extract_tb(exc.__traceback__)]
            logger.error(
                "unhandled_exception",
                extra={"exc_type": type(exc).__name__, "frames": frames[-5:]},
            )
            if response_started:
                raise
            response = error_response(
                ErrorCode.INTERNAL_ERROR, DEFAULT_MESSAGES[ErrorCode.INTERNAL_ERROR], 500
            )
            await response(scope, receive, send_with_headers)
        finally:
            route = scope.get("route")
            logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    # The route template, never the raw path: path segments are user input.
                    "route": getattr(route, "path", "unmatched"),
                    "status": status,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                    "error_code": state.get("error_code"),
                    "error_reason": state.get("error_reason"),
                },
            )


class BodyLimitMiddleware:
    """Rejects bodies over the route's limit, by Content-Length or while streaming in."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = body_limit_for(scope["path"])
        declared = dict(scope.get("headers", [])).get(b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > limit):
            await reject(scope, receive, send, "content_length")
            return

        received = 0
        rejected = False
        response_started = False

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            # After a 413 the inner app only ever answers a disconnect; drop that answer.
            if rejected:
                return
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        async def capped_receive() -> Message:
            nonlocal received, rejected
            if rejected:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit and not response_started:
                    # Answered here: FastAPI turns any error raised while it reads a body into
                    # its own 400, which would hide the contract code.
                    await reject(scope, receive, send, "streamed_body")
                    rejected = True
                    return {"type": "http.disconnect"}
            return message

        await self.app(scope, capped_receive, guarded_send)


async def reject(scope: Scope, receive: Receive, send: Send, reason: str) -> None:
    state = scope.setdefault("state", {})
    state["error_code"] = ErrorCode.PAYLOAD_TOO_LARGE.value
    state["error_reason"] = reason
    response = error_response(
        ErrorCode.PAYLOAD_TOO_LARGE, DEFAULT_MESSAGES[ErrorCode.PAYLOAD_TOO_LARGE], 413
    )
    await response(scope, receive, send)
