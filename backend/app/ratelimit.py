"""Per-client-IP rate limits (security.md, "Rate Limiting"). Limits are read from Settings."""

from __future__ import annotations

from slowapi import Limiter
from starlette.requests import Request

from app.config import get_settings

UNKNOWN_CLIENT = "unknown"


def client_ip(request: Request) -> str:
    """The caller's IP, trusting only as many X-Forwarded-For hops as our own proxies add.

    Each trusted proxy appends the address it saw, so the entry `hops` from the right was
    written by our outermost proxy; anything left of it is client-controlled and ignored.
    """
    hops = get_settings().trusted_proxy_hops
    forwarded = request.headers.get("x-forwarded-for")
    if hops and forwarded:
        chain = [part.strip() for part in forwarded.split(",") if part.strip()]
        if len(chain) >= hops:
            return chain[-hops]
    return request.client.host if request.client else UNKNOWN_CLIENT


limiter = Limiter(key_func=client_ip, headers_enabled=False)


def sessions_limit() -> str:
    return get_settings().rate_limit_sessions


def asr_limit() -> str:
    return get_settings().rate_limit_asr


def llm_limit() -> str:
    return get_settings().rate_limit_llm


def tts_limit() -> str:
    return get_settings().rate_limit_tts


def get_limit() -> str:
    return get_settings().rate_limit_get
