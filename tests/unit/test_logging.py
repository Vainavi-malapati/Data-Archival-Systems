"""Structured JSON logging, redaction and request-ID propagation (FR-OPS-008, SEC-SECRET-001)."""

from __future__ import annotations

import json
import logging

import pytest

from app.middleware.request_id import resolve_request_id
from app.observability.logging import REDACTED, JsonFormatter, redact, redact_text, request_id_ctx

pytestmark = pytest.mark.unit


def _format(message: str, **extra: object) -> dict:
    record = logging.LogRecord("archivaliq.test", logging.INFO, __file__, 1, message, (), None)
    for key, value in extra.items():
        setattr(record, key, value)
    return json.loads(JsonFormatter().format(record))


def test_log_line_is_json_with_required_fields():
    payload = _format("hello")
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "archivaliq.test"
    assert payload["timestamp"].endswith("Z")


def test_request_id_included_when_set():
    token = request_id_ctx.set("req-12345678")
    try:
        assert _format("x")["request_id"] == "req-12345678"
    finally:
        request_id_ctx.reset(token)


def test_sensitive_extra_fields_are_redacted():
    payload = _format("x", password="hunter2", database_url="postgresql://u:p@h/d", path="/ok")
    assert payload["password"] == REDACTED
    assert payload["database_url"] == REDACTED
    assert payload["path"] == "/ok"


def test_url_credentials_are_masked_in_messages():
    payload = _format("connecting to postgresql+psycopg://archivaliq:s3cr3t@db:5432/app")
    assert "s3cr3t" not in payload["message"]
    assert "archivaliq:" + REDACTED + "@db" in payload["message"]


def test_redact_nested_structures():
    data = {"outer": {"api_key": "k", "items": [{"token": "t"}, "postgres://u:pw@h/db"]}, "n": 1}
    result = redact(data)
    assert result["outer"]["api_key"] == REDACTED
    assert result["outer"]["items"][0]["token"] == REDACTED
    assert "pw" not in result["outer"]["items"][1]
    assert result["n"] == 1


def test_redact_text_leaves_plain_urls():
    assert redact_text("https://example.com/path") == "https://example.com/path"


@pytest.mark.parametrize(
    ("incoming", "echoed"),
    [("abcDEF12-3456._x", True), ("short", False), ("bad id with spaces!", False), (None, False)],
)
def test_request_id_validation(incoming, echoed):
    result = resolve_request_id(incoming)
    assert (result == incoming) is echoed
    assert 8 <= len(result) <= 64
