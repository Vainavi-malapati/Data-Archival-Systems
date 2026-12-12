"""ORM models for the foundation schema (docs/DATA_DICTIONARY.md §1, migration 0001_foundation).

Keep these definitions and the migration in sync; tests/integration/test_migrations.py
compares them with Alembic autogenerate and fails on any difference.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    REAL,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ROLE_NAMES = ("administrator", "viewer")
JOB_STATUSES = ("queued", "running", "succeeded", "failed", "dead", "cancelled")
CLAIMABLE_JOB_STATUSES = ("queued", "failed")
WORKER_STATUSES = ("running", "stopping", "stopped")
AUDIT_ACTOR_TYPES = ("user", "system", "worker")
AUDIT_OUTCOMES = ("success", "failure", "denied")


def _in(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def _ts(nullable: bool = False, default_now: bool = True) -> Any:
    return mapped_column(
        DateTime(timezone=True),
        nullable=nullable,
        server_default=func.now() if default_now else None,
    )


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (CheckConstraint(_in("name", ROLE_NAMES), name="name_allowed"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("auth_provider", ("local", "cognito")), name="auth_provider_allowed"),
        CheckConstraint(
            "auth_provider <> 'local' OR password_hash IS NOT NULL",
            name="local_requires_password_hash",
        ),
        UniqueConstraint("auth_provider", "external_subject"),
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    role_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("roles.id"), nullable=False)
    auth_provider: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text)
    external_subject: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    is_dev_account: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # approved = may view (demo) data. Administrators can revoke it.
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # Shared, password-less "Try live demo" principal (read-only, synthetic data only).
    is_guest: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    reset_requested_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)

    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    last_login_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)


class PasswordResetToken(Base):
    """Single-use, expiring reset token. Only the SHA-256 of the token is stored."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (Index("ix_password_reset_tokens_user_id", "user_id"),)

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = _ts()
    expires_at: Mapped[datetime] = _ts(default_now=False)
    used_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)
    issued_by: Mapped[str] = mapped_column(Text, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(_in("actor_type", AUDIT_ACTOR_TYPES), name="actor_type_allowed"),
        CheckConstraint(_in("outcome", AUDIT_OUTCOMES), name="outcome_allowed"),
        Index("ix_audit_logs_occurred_at", "occurred_at"),
        Index("ix_audit_logs_action", "action"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = _ts()
    actor_type: Mapped[str] = mapped_column(Text, nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    actor_label: Mapped[str | None] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str | None] = mapped_column(Text)
    target_id: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    request_id: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(_in("status", JOB_STATUSES), name="status_allowed"),
        CheckConstraint("max_attempts >= 1", name="max_attempts_positive"),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        CheckConstraint("progress IS NULL OR (progress >= 0 AND progress <= 1)", name="progress_range"),
        Index(
            "ix_jobs_claimable",
            "status",
            "priority",
            "run_after",
            postgresql_where=text(_in("status", CLAIMABLE_JOB_STATUSES)),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'queued'"))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("100"))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("3"))
    run_after: Mapped[datetime] = _ts()
    locked_by: Mapped[str | None] = mapped_column(Text)
    locked_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    last_error: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(Text, unique=True)
    progress: Mapped[float | None] = mapped_column(REAL)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    started_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)
    finished_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"
    __table_args__ = (
        CheckConstraint(_in("status", WORKER_STATUSES), name="status_allowed"),
        Index("ix_worker_heartbeats_last_seen_at", "last_seen_at"),
    )

    worker_id: Mapped[str] = mapped_column(Text, primary_key=True)
    hostname: Mapped[str] = mapped_column(Text, nullable=False)
    pid: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = _ts()
    last_seen_at: Mapped[datetime] = _ts()
    jobs_processed: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
