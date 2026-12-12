"""Public-demo accounts: instant registration, guest demo, password reset, change password, user management."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.db.models import PasswordResetToken
from app.main import create_app
from tests.conftest import ADMIN_EMAIL, TEST_PASSWORD, create_user

pytestmark = pytest.mark.integration

NEW = {"name": "Asha Rao", "email": "Asha.Rao@Example.test", "password": "secure-pass-42"}
NEW_PW = "brand-new-pass-77"


@pytest.fixture
def app(make_settings, test_database_url, session_factory):
    create_user(session_factory, ADMIN_EMAIL, "administrator")
    return create_app(make_settings(database_url=test_database_url))


def client(app):
    c = TestClient(app)
    c.headers["X-Requested-With"] = "ArchivalIQ"
    return c


def sign_in(c, email, password):
    return c.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_register_creates_viewer_with_immediate_read_only_access(app):
    with client(app) as c:
        r = c.post("/api/v1/auth/register", json=NEW)
        assert r.status_code == 201, r.text
        assert r.json() == {
            "email": "asha.rao@example.test",
            "display_name": "Asha Rao",
            "role": "viewer",
            "approved": True,
        }
        me = c.get("/api/v1/auth/me").json()
        assert me["authenticated"] and me["approved"] is True and me["is_guest"] is False
        for path in ("/api/v1/objects", "/api/v1/dashboard/summary", "/api/v1/recommendations", "/api/v1/datasets"):
            assert c.get(path).status_code == 200, path
        assert c.get("/api/v1/users").status_code == 403
        assert c.get("/api/v1/audit-logs").status_code == 403  # contains other users' emails
        assert c.post("/api/v1/models/train").status_code == 403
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


def test_auth_endpoints_require_csrf_header_and_reject_role_escalation(app):
    with TestClient(app) as c:
        for path in ("/api/v1/auth/register", "/api/v1/auth/demo", "/api/v1/auth/forgot", "/api/v1/auth/reset"):
            assert c.post(path, json={}).status_code == 403, path
    with client(app) as c:
        assert c.post("/api/v1/auth/register", json={**NEW, "role": "administrator"}).status_code == 422


def test_guest_demo_session(app):
    with client(app) as a, client(app) as b:
        out = a.post("/api/v1/auth/demo").json()
        assert out["role"] == "viewer" and out["approved"] is True
        assert b.post("/api/v1/auth/demo").status_code == 200  # shared principal, created once
        me = a.get("/api/v1/auth/me").json()
        assert me["is_guest"] is True
        assert a.get("/api/v1/objects").status_code == 200
        assert a.post("/api/v1/datasets/demo", json={"seed": 1}).status_code == 403
        r = a.post("/api/v1/auth/change-password", json={"current_password": "x", "new_password": NEW_PW})
        assert r.status_code == 403
        # The guest cannot sign in with a password or request a reset link.
        assert sign_in(b, "guest@demo.archivaliq.local", "anything-123").status_code == 401


def test_guest_demo_can_be_disabled(make_settings, test_database_url, session_factory):
    app = create_app(make_settings(database_url=test_database_url, guest_demo_enabled=False))
    with client(app) as c:
        assert c.post("/api/v1/auth/demo").status_code == 403


def test_forgot_is_generic_and_admin_link_resets_once(app, session_factory):
    with client(app) as user, client(app) as admin, client(app) as anon:
        assert user.post("/api/v1/auth/register", json=NEW).status_code == 201
        known = anon.post("/api/v1/auth/forgot", json={"email": NEW["email"]}).json()
        unknown = anon.post("/api/v1/auth/forgot", json={"email": "nobody@example.test"}).json()
        assert known == unknown  # no account enumeration
        assert known["delivery"] == "administrator"  # SMTP not configured in tests

        assert sign_in(admin, ADMIN_EMAIL, TEST_PASSWORD).status_code == 200
        target = next(u for u in admin.get("/api/v1/users").json()["items"] if u["email"] == "asha.rao@example.test")
        assert target["reset_requested_at"] is not None
        assert user.post(f"/api/v1/users/{target['id']}/reset-link").status_code == 403  # viewers cannot
        link = admin.post(f"/api/v1/users/{target['id']}/reset-link").json()
        assert link["expires_minutes"] == 30 and link["path"].startswith("/app/reset.html?token=")
        token = link["path"].split("token=", 1)[1]
        with session_factory() as s:  # only the hash is stored
            stored = s.execute(select(PasswordResetToken.token_hash)).scalars().all()
            assert token not in stored and len(stored) == 1

        assert anon.post("/api/v1/auth/reset", json={"token": token, "password": "weak"}).status_code == 400
        assert anon.post("/api/v1/auth/reset", json={"token": token, "password": NEW_PW}).status_code == 200
        assert anon.post("/api/v1/auth/reset", json={"token": token, "password": NEW_PW}).status_code == 400  # used
        assert user.get("/api/v1/objects").status_code == 401  # old session invalidated
        assert sign_in(anon, NEW["email"], NEW["password"]).status_code == 401
        assert sign_in(anon, NEW["email"], NEW_PW).status_code == 200
        after = next(u for u in admin.get("/api/v1/users").json()["items"] if u["email"] == "asha.rao@example.test")
        assert after["reset_requested_at"] is None
        actions = {a["action"] for a in admin.get("/api/v1/audit-logs", params={"page_size": 100}).json()["items"]}
        assert {"auth.reset_requested", "user.reset_link_issued", "auth.password_reset"} <= actions


def test_reset_token_expiry_and_reissue(app, session_factory):
    with client(app) as admin, client(app) as anon:
        assert anon.post("/api/v1/auth/register", json=NEW).status_code == 201
        assert sign_in(admin, ADMIN_EMAIL, TEST_PASSWORD).status_code == 200
        uid = next(u["id"] for u in admin.get("/api/v1/users").json()["items"] if u["role"] == "viewer")
        first = admin.post(f"/api/v1/users/{uid}/reset-link").json()["path"].split("token=")[1]
        second = admin.post(f"/api/v1/users/{uid}/reset-link").json()["path"].split("token=")[1]
        r = anon.post("/api/v1/auth/reset", json={"token": first, "password": NEW_PW})
        assert r.status_code == 400  # voided by the newer link
        with session_factory() as s, s.begin():
            s.execute(
                update(PasswordResetToken).values(expires_at=PasswordResetToken.created_at - timedelta(minutes=1))
            )
        assert anon.post("/api/v1/auth/reset", json={"token": second, "password": NEW_PW}).status_code == 400
        assert anon.post("/api/v1/auth/reset", json={"token": "x" * 43, "password": NEW_PW}).status_code == 400


def test_change_password(app):
    with client(app) as c, client(app) as other:
        assert c.post("/api/v1/auth/register", json=NEW).status_code == 201
        assert sign_in(other, NEW["email"], NEW["password"]).status_code == 200
        bad = c.post("/api/v1/auth/change-password", json={"current_password": "wrong-pass-1", "new_password": NEW_PW})
        assert bad.status_code == 400
        weak = c.post("/api/v1/auth/change-password", json={"current_password": NEW["password"], "new_password": "abc"})
        assert weak.status_code == 422
        ok = c.post("/api/v1/auth/change-password", json={"current_password": NEW["password"], "new_password": NEW_PW})
        assert ok.status_code == 200
        assert c.get("/api/v1/objects").status_code == 200  # this session gets a fresh cookie
        assert other.get("/api/v1/objects").status_code == 401  # other sessions signed out
        assert sign_in(other, NEW["email"], NEW_PW).status_code == 200


def test_admin_manages_users(app):
    with client(app) as user, client(app) as admin:
        assert user.post("/api/v1/auth/register", json=NEW).status_code == 201
        assert sign_in(admin, ADMIN_EMAIL, TEST_PASSWORD).status_code == 200
        target = next(u for u in admin.get("/api/v1/users").json()["items"] if u["role"] == "viewer")
        assert admin.patch(f"/api/v1/users/{target['id']}", json={"approved": False}).json()["approved"] is False
        assert user.get("/api/v1/objects").status_code == 403  # suspended
        assert admin.patch(f"/api/v1/users/{target['id']}", json={"approved": True}).status_code == 200
        assert user.get("/api/v1/objects").status_code == 200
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
