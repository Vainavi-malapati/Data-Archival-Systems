"""Persist worker liveness in `worker_heartbeats` using database time (FR-OPS-004)."""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import WorkerHeartbeat


def upsert_heartbeat(
    session: Session,
    *,
    worker_id: str,
    hostname: str,
    pid: int,
    version: str,
    status: str,
    jobs_processed: int,
) -> None:
    stmt = insert(WorkerHeartbeat).values(
        worker_id=worker_id,
        hostname=hostname,
        pid=pid,
        version=version,
        status=status,
        jobs_processed=jobs_processed,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[WorkerHeartbeat.worker_id],
        set_={
            "status": stmt.excluded.status,
            "jobs_processed": stmt.excluded.jobs_processed,
            "last_seen_at": func.now(),
        },
    )
    session.execute(stmt)
