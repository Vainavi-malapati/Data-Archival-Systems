"""Liveness and readiness endpoints (FR-OPS-002, FR-OPS-003; docs/API_SPEC.md §2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app import APP_NAME, __version__
from app.services import health
from app.timeutils import utc_now_iso

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    """Process liveness only; never touches external dependencies."""
    return {"status": "ok", "checked_at": utc_now_iso()}


@router.get("/ready")
def ready(request: Request) -> JSONResponse:
    """Report real dependency status; 503 when any required dependency is unavailable."""
    state = request.app.state
    settings = state.settings
    engine = state.engine

    db = health.check_database(engine)
    db_ok = db.status == health.OK
    migrations = health.check_migrations(engine, state.head_revision, db_ok=db_ok)
    if db_ok:
        with state.session_factory() as session:
            worker = health.check_worker(
                session,
                stale_after_seconds=settings.worker_stale_after_seconds,
                required=settings.worker_required_for_readiness,
                db_ok=True,
            )
            jobs = health.check_job_queue(session, db_ok=True)
    else:
        worker = health.check_worker(
            None,
            stale_after_seconds=settings.worker_stale_after_seconds,
            required=settings.worker_required_for_readiness,
            db_ok=False,
        )
        jobs = health.check_job_queue(None, db_ok=False)

    checks = [db, migrations, worker, jobs]
    status, code = health.aggregate(checks)
    body: dict[str, Any] = {
        "status": status,
        "checked_at": utc_now_iso(),
        "app": {
            "name": APP_NAME,
            "version": __version__,
            "environment": settings.app_env.value,
            "operating_mode": settings.operating_mode.value,
        },
        "checks": {c.name: c.as_dict() for c in checks},
    }
    return JSONResponse(status_code=code, content=jsonable_encoder(body))
