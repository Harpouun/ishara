"""Nothing a person says or signs may reach the logs."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.observability import JsonFormatter
from app.ratelimit import client_ip
from tests.conftest import make_settings
from tests.contract import example


def test_formatter_drops_unknown_fields() -> None:
    record = logging.LogRecord("ishara.api", logging.INFO, __file__, 1, "request", None, None)
    record.text = "عندي الحريق فراسي"
    record.status = 200
    line = JsonFormatter().format(record)
    assert "الحريق" not in line
    assert '"status": 200' in line


def test_request_logs_carry_no_content(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    formatter = JsonFormatter()
    with caplog.at_level(logging.INFO):
        client.post("/api/v1/gloss", json=example("gloss.request"))
        client.post("/api/v1/tts", json={"text": "سري جدا", "lang": "darija"})
    lines = [formatter.format(record) for record in caplog.records]
    joined = "\n".join(lines)
    assert "خود" not in joined
    assert "سري" not in joined
    assert '"route": "/gloss"' in joined


def make_request(forwarded: str | None, peer: str = "10.0.0.9") -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_client_ip_ignores_forwarded_header_by_default() -> None:
    assert client_ip(make_request("1.2.3.4")) == "10.0.0.9"


def test_client_ip_trusts_only_configured_hops(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = make_settings(trusted_proxy_hops=1)
    monkeypatch.setattr("app.ratelimit.get_settings", lambda: settings)
    # The client prepended a fake address; our proxy appended the real one.
    assert client_ip(make_request("6.6.6.6, 203.0.113.7")) == "203.0.113.7"
