"""Append-only audit trail writer (FR-AUD-001). There is intentionally no update/delete API."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import AuditLog
from app.observability.logging import redact, request_id_ctx


def record(
    session: Session,
    *,
    action: str,
    outcome: str,
    actor_type: str,
    actor_user_id: uuid.UUID | None = None,
    actor_label: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Add an audit entry to the session; the caller owns the transaction."""
    entry = AuditLog(
        action=action,
        outcome=outcome,
        actor_type=actor_type,
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        target_type=target_type,
        target_id=target_id,
        request_id=request_id_ctx.get(),
        details=redact(details or {}),
    )
    session.add(entry)
    return entry
