"""HTTP security headers, request IDs, error envelope and static delivery (SEC-HDR-001).

The app is built with a database URL that is never contacted: these endpoints do not use the DB.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.middleware.security_headers import BASE_HEADERS, HSTS_VALUE

pytestmark = pytest.mark.unit


@pytest.fixture
def client(make_settings):
    with TestClient(create_app(make_settings())) as c:
        yield c


@pytest.mark.parametrize("path", ["/api/v1/health/live", "/", "/css/tokens.css", "/api/v1/nope"])
def test_security_headers_on_every_response(client, path):
    response = client.get(path)
    for name, value in BASE_HEADERS.items():
        assert response.headers.get(name) == value, name
    assert "Strict-Transport-Security" not in response.headers


def test_csp_forbids_inline_script_and_framing(client):
    csp = client.get("/").headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp
    assert "unsafe-inline" not in csp
    assert "frame-ancestors 'none'" in csp


def test_api_responses_are_not_cached(client):
    assert client.get("/api/v1/health/live").headers["Cache-Control"] == "no-store"


def test_hsts_only_when_https_enforced(make_settings):
    with TestClient(create_app(make_settings(enforce_https=True))) as c:
        assert c.get("/api/v1/health/live").headers["Strict-Transport-Security"] == HSTS_VALUE


def test_request_id_echoed_or_generated(client):
    assert client.get("/", headers={"X-Request-ID": "client-req-0001"}).headers["X-Request-ID"] == (
        "client-req-0001"
    )
    generated = client.get("/", headers={"X-Request-ID": "<script>"}).headers["X-Request-ID"]
    assert generated != "<script>"
    assert len(generated) == 36


def test_liveness_ok_without_database(client):
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_unknown_api_path_returns_json_envelope(client):
    response = client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "trace-abc-123"})
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == "trace-abc-123"


def test_system_info_reflects_mode(client):
    info = client.get("/api/v1/system/info").json()
    assert info["operating_mode"] == "local"
    assert info["allowed_provenance"] == ["SAMPLE", "SYNTHETIC"]
    assert info["cloud_mutations_enabled"] is False


def test_frontend_pages_are_served(client):
    assert "System health" in client.get("/app/system-health.html").text
    assert client.get("/vendor/lucide/sprite.svg").status_code == 200


def test_api_docs_disabled_outside_dev(make_settings):
    cognito = {
        "auth_provider": "cognito",
        "cognito_user_pool_id": "p",
        "cognito_app_client_id": "c",
        "cognito_domain": "d",
    }
    app = create_app(make_settings(app_env="staging", enforce_https=True, **cognito))
    with TestClient(app) as c:
        assert c.get("/api/docs").status_code == 404
        assert c.get("/api/v1/openapi.json").status_code == 404
