"""Local authentication (ADR-004 local provider): Argon2id passwords, signed session cookies, RBAC.

Session cookie: HMAC-SHA256-signed payload {uid, exp, pv}. `pv` is a fingerprint of the user's
password hash, so changing a password (or deactivating the user) invalidates existing sessions.
Cookies are HttpOnly, SameSite=Strict and Secure when the request arrived over HTTPS.
CSRF: state-changing requests must carry `X-Requested-With: ArchivalIQ` (a custom header that
cross-site forms cannot send), in addition to SameSite=Strict.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, Request
from sqlalchemy import func, select

from app.db.models import Role, User

COOKIE = "archivaliq_session"
SESSION_TTL_SECONDS = 8 * 3600
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "ArchivalIQ"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def _fingerprint(password_hash: str | None) -> str:
    return hashlib.sha256((password_hash or "").encode()).hexdigest()[:16]


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


GUEST_TTL_SECONDS = 2 * 3600


def make_token(secret: bytes, user: User) -> str:
    ttl = GUEST_TTL_SECONDS if user.is_guest else SESSION_TTL_SECONDS
    body = _b64(
        json.dumps(
            {"uid": str(user.id), "exp": int(time.time()) + ttl, "pv": _fingerprint(user.password_hash)}
        ).encode()
    )
    sig = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def read_token(secret: bytes, token: str) -> dict | None:
    try:
        body, sig = token.split(".", 1)
        expected = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if int(data.get("exp", 0)) < time.time():
        return None
    return data


def role_name(session, user: User) -> str:
    return session.execute(select(Role.name).where(Role.id == user.role_id)).scalar_one()


def user_by_email(session, email: str) -> User | None:
    return session.execute(select(User).where(func.lower(User.email) == email.strip().lower())).scalar_one_or_none()


def current_user(request: Request) -> dict:
    """FastAPI dependency: authenticated user (401) plus CSRF check on unsafe methods (403)."""
    token = request.cookies.get(COOKIE)
    data = read_token(request.app.state.session_secret, token) if token else None
    if not data:
        raise HTTPException(status_code=401, detail="Sign in required")
    with request.app.state.session_factory() as s:
        user = s.get(User, uuid.UUID(data["uid"]))
        if user is None or not user.is_active or _fingerprint(user.password_hash) != data.get("pv"):
            raise HTTPException(status_code=401, detail="Session is no longer valid; sign in again")
        role = role_name(s, user)
    if request.method in UNSAFE and request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise HTTPException(status_code=403, detail="Missing CSRF header")
    return {
        "id": str(user.id),
        "email": user.email,
        "display_name": user.display_name,
        "role": role,
        "approved": bool(user.approved or role == "administrator"),
        "is_guest": bool(user.is_guest),
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


def require_approved(request: Request) -> dict:
    """Signed in AND approved by an administrator (gate for all organization data)."""
    user = current_user(request)
    if not user["approved"]:
        raise HTTPException(status_code=403, detail="Your account access has been suspended by an administrator")
    request.state.user = user
    return user


def demo_only(request: Request) -> bool:
    """Non-administrators may only see synthetic demonstration datasets (never private/imported data)."""
    user = getattr(request.state, "user", None)
    return not (user and user["role"] == "administrator")


def require_admin(request: Request) -> dict:
    user = current_user(request)
    if user["role"] != "administrator":
        raise HTTPException(status_code=403, detail="Administrator role required")
    return user


def require_csrf_header(request: Request) -> None:
    """For unauthenticated state-changing endpoints (login, register): blocks cross-site form posts."""
    if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise HTTPException(status_code=403, detail="Missing CSRF header")


class LoginRateLimiter:
    """At most `limit` login attempts per client per `window` seconds (in-memory, single process)."""

    def __init__(self, limit: int = 10, window: float = 300.0) -> None:
        self.limit, self.window = limit, window
        self._hits: dict[str, deque] = defaultdict(deque)

    def allowed(self, key: str) -> bool:
        """True unless `limit` FAILED attempts happened within the window (successes are not counted)."""
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        return len(q) < self.limit

    def record_failure(self, key: str) -> None:
        self._hits[key].append(time.monotonic())
