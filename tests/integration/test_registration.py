"""Self-service registration, approval gate and administrator user management."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import ADMIN_EMAIL, TEST_PASSWORD, create_user

pytestmark = pytest.mark.integration
NEW = {"name": "Asha Rao", "email": "Asha.Rao@Example.test", "password": "secure-pass-42"}


@pytest.fixture
def app(make_settings, test_database_url, session_factory):
    create_user(session_factory, ADMIN_EMAIL, "administrator")
    return create_app(make_settings(database_url=test_database_url))


def client(app):
    c = TestClient(app)
    c.headers["X-Requested-With"] = "ArchivalIQ"
    return c


def test_register_creates_unapproved_viewer_without_data_access(app):
    with client(app) as c:
        r = c.post("/api/v1/auth/register", json=NEW)
        assert r.status_code == 201, r.text
        assert r.json() == {
            "email": "asha.rao@example.test",
            "display_name": "Asha Rao",
            "role": "viewer",
            "approved": False,
        }
        me = c.get("/api/v1/auth/me").json()
        assert me["authenticated"] and me["approved"] is False
        for path in ("/api/v1/objects", "/api/v1/dashboard/summary", "/api/v1/recommendations", "/api/v1/users"):
            assert c.get(path).status_code == 403, path
        assert c.post("/api/v1/auth/register", json=NEW).status_code == 409  # duplicate (case-insensitive)


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({**NEW, "email": "not-an-email"}, "email"),
        ({**NEW, "password": "short1"}, "password"),
        ({**NEW, "password": "onlyletterspassword"}, "password"),
        ({**NEW, "name": "   "}, "name"),
    ],
)
def test_register_validation(app, body, field):
    with client(app) as c:
        r = c.post("/api/v1/auth/register", json=body)
        assert r.status_code == 422
        assert any(d["loc"][-1] == field for d in r.json()["error"]["details"])


def test_register_requires_csrf_header_and_rejects_role_escalation(app):
    with TestClient(app) as c:
        assert c.post("/api/v1/auth/register", json=NEW).status_code == 403
    with client(app) as c:
        assert c.post("/api/v1/auth/register", json={**NEW, "role": "administrator"}).status_code == 422


def test_admin_approves_and_manages_users(app):
    with client(app) as user, client(app) as admin:
        assert user.post("/api/v1/auth/register", json=NEW).status_code == 201
        assert (
            admin.post("/api/v1/auth/login", json={"email": ADMIN_EMAIL, "password": TEST_PASSWORD}).status_code == 200
        )
        listing = admin.get("/api/v1/users", params={"status": "pending"}).json()
        assert listing["pending"] == 1
        target = listing["items"][0]
        assert target["role"] == "viewer" and target["approved"] is False

        assert admin.patch(f"/api/v1/users/{target['id']}", json={"approved": True}).json()["approved"] is True
        assert user.get("/api/v1/objects").status_code == 200  # approved viewer can read
        assert user.post("/api/v1/models/train").status_code == 403  # but cannot change anything
        assert user.get("/api/v1/users").status_code == 403

        assert admin.patch(f"/api/v1/users/{target['id']}", json={"is_active": False}).status_code == 200
        assert user.get("/api/v1/objects").status_code == 401  # deactivated: session no longer valid

        me = admin.get("/api/v1/auth/me").json()
        assert admin.patch(f"/api/v1/users/{me['id']}", json={"role": "viewer"}).status_code == 409
        assert admin.patch(f"/api/v1/users/{target['id']}", json={"role": "owner"}).status_code == 422
        audit = admin.get("/api/v1/audit-logs", params={"action": "user."}).json()["items"]
        assert {"user.registered", "user.updated"} <= {a["action"] for a in audit}


def test_registration_rate_limited(app):
    with client(app) as c:
        codes = [
            c.post("/api/v1/auth/register", json={**NEW, "email": f"u{i}@example.test"}).status_code for i in range(7)
        ]
        assert codes[:5] == [201] * 5 and 429 in codes
