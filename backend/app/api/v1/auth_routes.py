"""Sign in, self-service registration, sign out and current-user endpoints (local provider)."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.auth import (
    COOKIE,
    SESSION_TTL_SECONDS,
    current_user,
    hash_password,
    make_token,
    require_csrf_header,
    role_name,
    user_by_email,
    verify_password,
)
from app.db.models import Role, User
from app.services import audit
from app.services.common import now_utc

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(require_csrf_header)])
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,}$")
MIN_PASSWORD = 10


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=1, max_length=200)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=MIN_PASSWORD, max_length=200)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Name is required")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.fullmatch(v):
            raise ValueError("Enter a valid email address")
        return v

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("Password must contain at least one letter and one number")
        return v


def _https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def _client(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")


def _set_session(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE, token, max_age=SESSION_TTL_SECONDS, httponly=True, samesite="strict", secure=_https(request), path="/"
    )


def _user_out(s, user: User) -> dict[str, Any]:
    role = role_name(s, user)
    return {
        "email": user.email,
        "display_name": user.display_name,
        "role": role,
        "approved": bool(user.approved or role == "administrator"),
    }


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    client = _client(request)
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
            out = _user_out(s, user)
    # Raised after the transaction commits, so the failed-login audit entry is kept.
    if out is None:
        request.app.state.login_limiter.record_failure(client)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    _set_session(request, response, token)
    return out


@router.post("/register", status_code=201)
def register(body: RegisterRequest, request: Request, response: Response) -> dict[str, Any]:
    """Create a viewer account that has NO access to organization data until an administrator approves it."""
    client = _client(request)
    limiter = request.app.state.register_limiter
    if not limiter.allowed(client):
        raise HTTPException(status_code=429, detail="Too many registrations from this network; try again later")
    limiter.record_failure(client)  # every registration attempt counts toward the limit
    with request.app.state.session_factory() as s, s.begin():
        if user_by_email(s, body.email) is not None:
            raise HTTPException(status_code=409, detail="An account with this email already exists; sign in instead")
        viewer = s.query(Role).filter(Role.name == "viewer").one()
        user = User(
            email=body.email,
            display_name=body.name,
            role_id=viewer.id,
            auth_provider="local",
            password_hash=hash_password(body.password),
            approved=False,
            last_login_at=now_utc(),
        )
        s.add(user)
        s.flush()
        audit.record(
            s,
            action="user.registered",
            outcome="success",
            actor_type="user",
            actor_user_id=user.id,
            actor_label=body.email,
            target_type="user",
            target_id=str(user.id),
            details={"role": "viewer", "approved": False, "client": client},
        )
        token = make_token(request.app.state.session_secret, user)
        out = _user_out(s, user)
    _set_session(request, response, token)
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
