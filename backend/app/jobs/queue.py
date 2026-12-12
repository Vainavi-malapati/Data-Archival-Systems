"""Job queue operations using `SELECT ... FOR UPDATE SKIP LOCKED` (FR-OPS-007).

All functions operate inside the caller's transaction; the caller commits.
Delivery is at-least-once: handlers must be idempotent.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import CLAIMABLE_JOB_STATUSES, JOB_STATUSES, Job

MAX_ERROR_LENGTH = 2000
BACKOFF_BASE_SECONDS = 5.0
BACKOFF_CAP_SECONDS = 600.0


@dataclass(frozen=True)
class ClaimedJob:
    id: uuid.UUID
    job_type: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int


def backoff_seconds(
    attempts: int, base: float = BACKOFF_BASE_SECONDS, cap: float = BACKOFF_CAP_SECONDS
) -> float:
    """Exponential backoff after the given (1-based) attempt number, capped."""
    if attempts < 1:
        return 0.0
    return min(base * (2 ** (attempts - 1)), cap)


def enqueue(
    session: Session,
    job_type: str,
    payload: dict[str, Any] | None = None,
    *,
    priority: int = 100,
    max_attempts: int = 3,
    idempotency_key: str | None = None,
    delay_seconds: float = 0.0,
) -> uuid.UUID:
    """Insert a job. With an idempotency key, an existing job with that key is returned instead."""
    job_id = uuid.uuid4()
    stmt = (
        insert(Job)
        .values(
            id=job_id,
            job_type=job_type,
            payload=payload or {},
            priority=priority,
            max_attempts=max_attempts,
            idempotency_key=idempotency_key,
            run_after=func.now() + timedelta(seconds=delay_seconds),
        )
        .on_conflict_do_nothing(index_elements=[Job.idempotency_key])
        .returning(Job.id)
    )
    inserted = session.execute(stmt).scalar_one_or_none()
    if inserted is not None:
        return inserted
    existing = session.execute(
        select(Job.id).where(Job.idempotency_key == idempotency_key)
    ).scalar_one()
    return existing


def cancel_pending(session: Session) -> int:
    """Mark claimable jobs with cancel_requested as cancelled (they are never executed)."""
    result = session.execute(
        update(Job)
        .where(Job.status.in_(CLAIMABLE_JOB_STATUSES), Job.cancel_requested.is_(True))
        .values(status="cancelled", finished_at=func.now(), updated_at=func.now())
    )
    return result.rowcount or 0


def claim_next(session: Session, worker_id: str) -> ClaimedJob | None:
    """Atomically claim the highest-priority due job, skipping rows locked by other workers."""
    cancel_pending(session)
    job = session.execute(
        select(Job)
        .where(
            Job.status.in_(CLAIMABLE_JOB_STATUSES),
            Job.run_after <= func.now(),
            Job.cancel_requested.is_(False),
        )
        .order_by(Job.priority, Job.run_after)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).scalar_one_or_none()
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    job.locked_by = worker_id
    job.locked_at = func.now()
    job.started_at = func.coalesce(Job.started_at, func.now())
    job.updated_at = func.now()
    session.flush()
    return ClaimedJob(
        id=job.id,
        job_type=job.job_type,
        payload=dict(job.payload),
        attempts=job.attempts,
        max_attempts=job.max_attempts,
    )


def complete(session: Session, job_id: uuid.UUID, result: dict[str, Any] | None = None) -> None:
    session.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(
            status="succeeded",
            result=result,
            progress=1.0,
            locked_by=None,
            locked_at=None,
            last_error=None,
            finished_at=func.now(),
            updated_at=func.now(),
        )
    )


def fail(session: Session, job_id: uuid.UUID, error: str, *, permanent: bool = False) -> str:
    """Record a failure. Returns the new status: 'failed' (retry scheduled) or 'dead'."""
    job = session.get(Job, job_id, with_for_update=True)
    if job is None:
        raise LookupError(f"job {job_id} not found")
    exhausted = permanent or job.attempts >= job.max_attempts
    job.last_error = error[:MAX_ERROR_LENGTH]
    job.locked_by = None
    job.locked_at = None
    job.updated_at = func.now()
    if exhausted:
        job.status = "dead"
        job.finished_at = func.now()
    else:
        job.status = "failed"
        job.run_after = func.now() + timedelta(seconds=backoff_seconds(job.attempts))
    session.flush()
    return job.status


def reclaim_stale(session: Session, lock_timeout_seconds: float) -> int:
    """Release running jobs whose lock is older than the timeout (crashed or hung worker)."""
    cutoff = func.now() - timedelta(seconds=lock_timeout_seconds)
    stale = (
        session.execute(
            select(Job)
            .where(Job.status == "running", Job.locked_at < cutoff)
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )
    for job in stale:
        job.last_error = f"lock expired (held by {job.locked_by})"
        job.locked_by = None
        job.locked_at = None
        job.updated_at = func.now()
        if job.attempts >= job.max_attempts:
            job.status = "dead"
            job.finished_at = func.now()
        else:
            job.status = "failed"
            job.run_after = func.now()
    session.flush()
    return len(stale)


def request_cancel(session: Session, job_id: uuid.UUID) -> bool:
    result = session.execute(
        update(Job)
        .where(Job.id == job_id, Job.status.in_((*CLAIMABLE_JOB_STATUSES, "running")))
        .values(cancel_requested=True, updated_at=func.now())
    )
    return bool(result.rowcount)


def is_cancel_requested(session: Session, job_id: uuid.UUID) -> bool:
    return bool(session.execute(select(Job.cancel_requested).where(Job.id == job_id)).scalar())


def mark_cancelled(session: Session, job_id: uuid.UUID) -> None:
    session.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(
            status="cancelled",
            locked_by=None,
            locked_at=None,
            finished_at=func.now(),
            updated_at=func.now(),
        )
    )


def status_counts(session: Session) -> dict[str, int]:
    rows = session.execute(select(Job.status, func.count()).group_by(Job.status)).all()
    counts = dict.fromkeys(JOB_STATUSES, 0)
    counts.update({status: int(n) for status, n in rows})
    return counts
