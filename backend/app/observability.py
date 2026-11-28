"""Structured, content-free logging. Log records carry ids, timings and codes only."""

from __future__ import annotations

import json
import logging
import secrets
from contextvars import ContextVar
from datetime import UTC, datetime

REQUEST_ID_PREFIX = "req_"
REQUEST_ID_BYTES = 8

_request_id: ContextVar[str] = ContextVar("request_id", default="")

# Only these extra fields reach the log line, so a stray `extra={"text": ...}` is dropped
# instead of leaking a transcript.
ALLOWED_FIELDS = frozenset(
    {
        "request_id",
        "method",
        "route",
        "status",
        "latency_ms",
        "error_code",
        "error_reason",
        "provider",
        "attempt",
        "exc_type",
        "frames",
        "room",
        "prompt",
    }
)


def new_request_id() -> str:
    return f"{REQUEST_ID_PREFIX}{secrets.token_hex(REQUEST_ID_BYTES)}"


def set_request_id(request_id: str) -> None:
    _request_id.set(request_id)


def current_request_id() -> str:
    return _request_id.get()


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        request_id = current_request_id()
        if request_id:
            entry["request_id"] = request_id
        for field in ALLOWED_FIELDS:
            if field in record.__dict__:
                entry[field] = record.__dict__[field]
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Uvicorn's own access log prints raw paths and query strings; ours replaces it.
    logging.getLogger("uvicorn.access").disabled = True
    # Third-party clients log request URLs and sometimes bodies at DEBUG/INFO.
    for name in ("httpx", "httpx2", "anthropic", "livekit", "aiohttp"):
        logging.getLogger(name).setLevel(logging.WARNING)
