"""Account services: password policy, single-use reset tokens, optional SMTP delivery, guest demo principal.

Reset tokens: 32 random bytes (URL-safe); only their SHA-256 is stored; they expire after
RESET_TTL and are single-use. Issuing a new token voids older unused ones.

Email delivery is optional and zero-cost: any SMTP account the operator already has (for example
a Gmail app password) configured through SMTP_* settings, plus PUBLIC_BASE_URL. Reset links are
never built from the request Host header (prevents host-header poisoning). Without SMTP, the
request is recorded and an administrator issues a one-time link from User management.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.db.models import PasswordResetToken, Role, User
from app.services.common import now_utc

RESET_TTL = timedelta(minutes=30)
GUEST_EMAIL = "guest@demo.archivaliq.local"
MIN_PASSWORD = 10


def password_problem(password: str) -> str | None:
    if len(password) < MIN_PASSWORD:
        return f"Password must be at least {MIN_PASSWORD} characters"
    if len(password) > 200:
        return "Password is too long"
    if not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        return "Password must contain at least one letter and one number"
    return None


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_reset_token(session: Session, user: User, *, issued_by: str) -> str:
    now = now_utc()
    session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    token = secrets.token_urlsafe(32)
    session.add(
        PasswordResetToken(token_hash=_digest(token), user_id=user.id, expires_at=now + RESET_TTL, issued_by=issued_by)
    )
    return token


def consume_reset_token(session: Session, token: str, new_password: str) -> User:
    """Validate and use a token. Raises ValueError with a user-safe message."""
    if not token or len(token) > 200:
        raise ValueError("This reset link is invalid or has expired")
    row = session.get(PasswordResetToken, _digest(token), with_for_update=True)
    now = now_utc()
    if row is None or row.used_at is not None or row.expires_at < now:
        raise ValueError("This reset link is invalid or has expired")
    user = session.get(User, row.user_id)
    if user is None or not user.is_active or user.is_guest:
        raise ValueError("This reset link is invalid or has expired")
    problem = password_problem(new_password)
    if problem:
        raise ValueError(problem)
    row.used_at = now
    user.password_hash = hash_password(new_password)  # also invalidates existing sessions
    user.reset_requested_at = None
    return user


def email_configured(settings) -> bool:
    return bool(settings.smtp_host and settings.smtp_from and settings.public_base_url)


def send_reset_email(settings, to: str, token: str) -> None:
    link = f"{settings.public_base_url.rstrip('/')}/app/reset.html?token={token}"
    msg = EmailMessage()
    msg["Subject"] = "Reset your ArchivalIQ password"
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(
        "A password reset was requested for your ArchivalIQ account.\n\n"
        f"Open this link within 30 minutes to choose a new password (it works once):\n{link}\n\n"
        "If you did not request this, ignore this email; your password is unchanged."
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        smtp.send_message(msg)


def guest_user(session: Session) -> User:
    """The shared read-only guest principal (created on first use; no usable password)."""
    user = session.execute(select(User).where(User.email == GUEST_EMAIL)).scalar_one_or_none()
    if user is None:
        viewer = session.execute(select(Role.id).where(Role.name == "viewer")).scalar_one()
        user = User(
            email=GUEST_EMAIL,
            display_name="Demo guest",
            role_id=viewer,
            auth_provider="local",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            approved=True,
            is_guest=True,
        )
        session.add(user)
        session.flush()
    return user
