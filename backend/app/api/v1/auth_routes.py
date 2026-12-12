"""Login, logout and current-user endpoints (FR-AUTH-001..004, local provider)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth import COOKIE, SESSION_TTL_SECONDS, current_user, make_token, role_name, user_by_email, verify_password
from app.services import audit
from app.services.common import now_utc

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=1, max_length=200)


def _https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    client = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")
    if not request.app.state.login_limiter.allowed(client):
        raise HTTPException(status_code=429, detail="Too many sign-in attempts; wait a few minutes")
    with request.app.state.session_factory() as s, s.begin():
        user = user_by_email(s, body.email)
        ok = user is not None and user.is_active and verify_password(user.password_hash, body.password)
        audit.record(
            s,
            action="auth.login",
            outcome="success" if ok else "failure",
            actor_type="user",
            actor_user_id=user.id if ok else None,
            actor_label=body.email.strip().lower()[:320],
            details={"client": client},
        )
        out = None
        if ok:
            user.last_login_at = now_utc()
            token = make_token(request.app.state.session_secret, user)
            out = {"email": user.email, "display_name": user.display_name, "role": role_name(s, user)}
    # Raised after the transaction commits, so the failed-login audit entry is kept.
    if out is None:
        request.app.state.login_limiter.record_failure(client)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    response.set_cookie(
        COOKIE, token, max_age=SESSION_TTL_SECONDS, httponly=True, samesite="strict", secure=_https(request), path="/"
    )
    return out


@router.post("/logout")
def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(COOKIE, path="/")
    return {"status": "signed out"}


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    """Current user, or {"authenticated": false} for anonymous visitors (no 401 noise on public pages)."""
    try:
        return {"authenticated": True, **current_user(request)}
    except HTTPException:
        return {"authenticated": False}
