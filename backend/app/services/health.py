"""Dependency checks for readiness (FR-OPS-003).

Each check returns a `CheckResult`; `aggregate` (pure) derives overall status and HTTP code.
Database errors are reported by exception class only, never with connection details.
If the database check fails, dependent checks are reported `unknown` without reconnecting,
so readiness stays fast during an outage.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import WorkerHeartbeat
from app.jobs.queue import status_counts
from app.timeutils import utc_iso

OK = "ok"


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str
    required: bool
    detail: str | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "required": self.required,
            **self.data,
            "detail": self.detail,
        }


def aggregate(checks: list[CheckResult]) -> tuple[str, int]:
    """Ready only when every required check is ok."""
    if all(c.status == OK for c in checks if c.required):
        return "ready", 200
    return "not_ready", 503


def _unknown(name: str, required: bool, data: dict[str, Any] | None = None) -> CheckResult:
    return CheckResult(name, "unknown", required, "database unavailable", data or {})


def check_database(engine: Engine) -> CheckResult:
    started = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        return CheckResult(
            "database",
            "unavailable",
            True,
            f"connection failed ({type(exc).__name__})",
            {"latency_ms": None},
        )
    latency = round((time.perf_counter() - started) * 1000, 2)
    return CheckResult("database", OK, True, None, {"latency_ms": latency})


def check_migrations(engine: Engine, head: str, *, db_ok: bool) -> CheckResult:
    data: dict[str, Any] = {"current_revision": None, "head_revision": head}
    if not db_ok:
        return _unknown("migrations", True, data)
    try:
        with engine.connect() as conn:
            current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except ProgrammingError:
        return CheckResult("migrations", "unknown", True, "alembic_version table not found", data)
    except SQLAlchemyError as exc:
        return CheckResult(
            "migrations", "unknown", True, f"query failed ({type(exc).__name__})", data
        )
    data["current_revision"] = current
    if current == head:
        return CheckResult("migrations", OK, True, None, data)
    return CheckResult(
        "migrations", "pending", True, "database is not at the expected revision", data
    )


def check_worker(
    session: Session | None, *, stale_after_seconds: float, required: bool, db_ok: bool
) -> CheckResult:
    data: dict[str, Any] = {
        "active_workers": 0,
        "last_heartbeat_at": None,
        "age_seconds": None,
        "stale_after_seconds": stale_after_seconds,
    }
    if not db_ok or session is None:
        return _unknown("worker", required, data)
    try:
        newest_age = func.extract("epoch", func.now() - func.max(WorkerHeartbeat.last_seen_at))
        row = session.execute(
            select(func.max(WorkerHeartbeat.last_seen_at), newest_age).where(
                WorkerHeartbeat.status == "running"
            )
        ).one()
        active = session.execute(
            select(func.count())
            .select_from(WorkerHeartbeat)
            .where(
                WorkerHeartbeat.status == "running",
                func.extract("epoch", func.now() - WorkerHeartbeat.last_seen_at)
                <= stale_after_seconds,
            )
        ).scalar_one()
    except SQLAlchemyError as exc:
        return CheckResult(
            "worker", "unknown", required, f"query failed ({type(exc).__name__})", data
        )

    last_seen, age = row
    data["active_workers"] = int(active)
    if last_seen is None:
        return CheckResult(
            "worker", "missing", required, "no running worker heartbeat recorded", data
        )
    data["last_heartbeat_at"] = utc_iso(last_seen, timespec="milliseconds")
    data["age_seconds"] = round(float(age), 1)
    if float(age) > stale_after_seconds:
        return CheckResult(
            "worker", "stale", required, "newest heartbeat is older than the threshold", data
        )
    return CheckResult("worker", OK, required, None, data)


def check_job_queue(session: Session | None, *, db_ok: bool) -> CheckResult:
    if not db_ok or session is None:
        return _unknown("job_queue", False, {"counts": None})
    try:
        counts = status_counts(session)
    except SQLAlchemyError as exc:
        return CheckResult(
            "job_queue", "unknown", False, f"query failed ({type(exc).__name__})", {"counts": None}
        )
    return CheckResult("job_queue", OK, False, None, {"counts": counts})
