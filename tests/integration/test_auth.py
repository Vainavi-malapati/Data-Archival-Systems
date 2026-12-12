"""Authentication, RBAC, CSRF and session invalidation against PostgreSQL (FR-AUTH, SEC-AUTHZ, SEC-CSRF)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.db.models import User
from app.main import create_app
from tests.conftest import ADMIN_EMAIL, TEST_PASSWORD, VIEWER_EMAIL, create_user, login

pytestmark = pytest.mark.integration


@pytest.fixture
def client(make_settings, test_database_url, session_factory):
    create_user(session_factory, ADMIN_EMAIL, "administrator")
    create_user(session_factory, VIEWER_EMAIL, "viewer")
    with TestClient(create_app(make_settings(database_url=test_database_url))) as c:
        c.headers["X-Requested-With"] = "ArchivalIQ"
        yield c


def test_protected_routes_require_sign_in(client):
    for path in ("/api/v1/objects", "/api/v1/dashboard/summary", "/api/v1/recommendations", "/api/v1/audit-logs"):
        assert client.get(path).status_code == 401, path
    assert client.get("/api/v1/health/live").status_code == 200
    assert client.get("/api/v1/system/info").status_code == 200
    assert client.get("/api/v1/auth/me").json() == {"authenticated": False}


def test_login_success_sets_httponly_cookie(client):
    r = client.post("/api/v1/auth/login", json={"email": ADMIN_EMAIL.upper(), "password": TEST_PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    me = client.get("/api/v1/auth/me").json()
    assert me["authenticated"] is True and me["role"] == "administrator"
    assert client.get("/api/v1/objects").status_code == 200


def test_wrong_password_and_unknown_user_rejected(client):
    assert client.post("/api/v1/auth/login", json={"email": ADMIN_EMAIL, "password": "nope"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "x@y.z", "password": "nope"}).status_code == 401


def test_viewer_cannot_mutate(client):
    login(client, VIEWER_EMAIL)
    assert client.get("/api/v1/objects").status_code == 200
    assert client.post("/api/v1/datasets/demo", json={}).status_code == 403
    assert client.post("/api/v1/datasets/reset-demo", json={"confirm": "RESET"}).status_code == 403
    assert client.post("/api/v1/models/train").status_code == 403


def test_csrf_header_required_for_mutations(client):
    login(client)
    del client.headers["X-Requested-With"]
    assert client.post("/api/v1/datasets/reset-demo", json={"confirm": "RESET"}).status_code == 403


def test_tampered_cookie_rejected(client):
    login(client)
    token = client.cookies.get("archivaliq_session")
    client.cookies.clear()  # replace (not add) the session cookie
    client.cookies.set("archivaliq_session", token[:-2] + ("A" if token[-1] != "A" else "B") + token[-1])
    assert client.get("/api/v1/objects").status_code == 401


def test_password_change_invalidates_session(client, session_factory):
    login(client)
    assert client.get("/api/v1/objects").status_code == 200
    with session_factory() as s, s.begin():
        u = s.query(User).filter(User.email == ADMIN_EMAIL).one()
        u.password_hash = hash_password("a-new-password-123")
    assert client.get("/api/v1/objects").status_code == 401


def test_login_rate_limited(client):
    codes = [
        client.post("/api/v1/auth/login", json={"email": ADMIN_EMAIL, "password": "bad"}).status_code for _ in range(12)
    ]
    assert 429 in codes
