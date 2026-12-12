"""Datasets, jobs, objects, events, simulator and dashboard endpoints."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.v1.deps import db, is_live, page_params, require_local_demo, row, ser
from app.auth import demo_only, require_admin
from app.db.domain import (
    AccessEvent,
    Dataset,
    MigrationOperation,
    ModelVersion,
    ObjectForecast,
    Policy,
    Recommendation,
    StorageObject,
)
from app.db.models import AuditLog, Job
from app.jobs import queue
from app.services import audit, datasets, events, intelligence
from app.services.common import active_dataset, daily_counts, now_utc

router = APIRouter()
DB = Annotated[Session, Depends(db)]
Actor = Annotated[str, Depends(require_local_demo)]

OBJECT_FIELDS = (
    "id",
    "key",
    "category",
    "size_bytes",
    "storage_class",
    "class_since",
    "object_created_at",
    "last_access_at",
    "access_count",
    "migration_count",
    "last_migrated_at",
    "protected",
    "provenance",
    "demo_role",
)
SORTS = {
    "key": StorageObject.key,
    "size": StorageObject.size_bytes,
    "access_count": StorageObject.access_count,
    "last_access": StorageObject.last_access_at,
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DemoRequest(Strict):
    seed: int = Field(20261212, ge=0, le=2**31 - 1)
    num_objects: int = Field(300, ge=20, le=1000)
    days: int = Field(180, ge=150, le=365)
    train: bool = True


class ResetRequest(Strict):
    confirm: str


class EventRequest(Strict):
    object_id: uuid.UUID
    count: int = Field(1, ge=1, le=200)


class SimulatorUpdate(Strict):
    running: bool | None = None
    events_per_minute: int | None = Field(None, ge=1, le=600)
    target_object_id: uuid.UUID | None = None
    clear_target: bool = False


def _job_out(job: Job) -> dict[str, Any]:
    return row(
        job,
        ("id", "job_type", "status", "attempts", "progress", "last_error", "created_at", "started_at", "finished_at"),
    ) | {"result": job.result}


def visible(session: Session, request: Request, obj: StorageObject) -> bool:
    """Non-administrators may only access objects of synthetic demonstration datasets."""
    if not demo_only(request):
        return True
    ds = session.get(Dataset, obj.dataset_id)
    return bool(ds and ds.is_demo)


# --------------------------------------------------------------------------- datasets & jobs
@router.get("/datasets")
def list_datasets(request: Request, session: DB) -> dict[str, Any]:
    items = []
    dq = select(Dataset).order_by(Dataset.created_at.desc())
    if demo_only(request):
        dq = dq.where(Dataset.is_demo.is_(True))
    for ds in session.execute(dq).scalars():
        n = session.execute(
            select(func.count()).select_from(StorageObject).where(StorageObject.dataset_id == ds.id)
        ).scalar_one()
        e = session.execute(
            select(func.count()).select_from(AccessEvent).join(StorageObject).where(StorageObject.dataset_id == ds.id)
        ).scalar_one()
        items.append(
            row(ds, ("id", "name", "provenance", "is_demo", "manifest", "reference_time", "created_at"))
            | {"objects": n, "events": e}
        )
    return {"items": items, "active_dataset_id": items[0]["id"] if items else None}


@router.post("/datasets/demo", status_code=202)
def create_demo(body: DemoRequest, session: DB, actor: Actor) -> dict[str, Any]:
    if session.execute(select(Dataset.id).where(Dataset.is_demo.is_(True))).first():
        raise HTTPException(status_code=409, detail="A demonstration dataset already exists; reset it first")
    job_id = queue.enqueue(
        session,
        "dataset.generate_demo",
        body.model_dump(),
        priority=5,
        idempotency_key=f"demo:{body.seed}:{int(now_utc().timestamp() // 60)}",
    )
    session.commit()
    return {"job_id": str(job_id)}


@router.post("/datasets/reset-demo")
def reset_demo(body: ResetRequest, session: DB, actor: Actor) -> dict[str, Any]:
    if body.confirm != "RESET":
        raise HTTPException(status_code=422, detail="Type RESET to confirm deletion of demonstration data")
    result = datasets.reset_demo_data(session, actor=actor)
    session.commit()
    return result


@router.post("/datasets/import")
async def import_csv(
    request: Request,
    session: DB,
    actor: Actor,
    name: Annotated[str, Query(min_length=1, max_length=200)],
    provenance: Annotated[str, Query(pattern="^(SAMPLE|SYNTHETIC|HISTORICAL)$")],
) -> dict[str, Any]:
    allowed = [p.value for p in request.app.state.settings.allowed_provenance]
    if provenance not in allowed:
        raise HTTPException(status_code=422, detail=f"provenance {provenance} is not allowed in this mode ({allowed})")
    body = await request.body()
    if len(body) > datasets.MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV too large (max 5 MB)")
    try:
        result = datasets.import_csv(session, body.decode("utf8"), name=name, provenance=provenance, actor=actor)
    except (datasets.DatasetError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    session.commit()
    return result


@router.get("/jobs/{job_id}")
def get_job(job_id: uuid.UUID, session: DB) -> dict[str, Any]:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return _job_out(job)


@router.get("/jobs")
def list_jobs(session: DB, limit: int = Query(20, ge=1, le=100)) -> dict[str, Any]:
    jobs = session.execute(select(Job).order_by(Job.created_at.desc()).limit(limit)).scalars()
    return {"items": [_job_out(j) for j in jobs]}


# --------------------------------------------------------------------------- objects
def _latest_recs(session: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, Recommendation]:
    if not ids:
        return {}
    recs = session.execute(
        select(Recommendation).where(
            Recommendation.object_id.in_(ids), Recommendation.status.in_(("pending", "informational"))
        )
    ).scalars()
    return {r.object_id: r for r in recs}


@router.get("/objects")
def list_objects(
    request: Request,
    session: DB,
    q: str = Query("", max_length=200),
    storage_class: str | None = None,
    category: str | None = None,
    sort: str = "key",
    order: str = "asc",
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    ds = active_dataset(session, demo_only=demo_only(request))
    if ds is None:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "dataset": None}
    offset, limit = page_params(page, page_size)
    if sort not in SORTS or order not in ("asc", "desc"):
        raise HTTPException(status_code=422, detail=f"sort must be one of {sorted(SORTS)} and order asc|desc")
    filters = [StorageObject.dataset_id == ds.id]
    if q:
        filters.append(StorageObject.key.ilike(f"%{q.replace('%', '').replace('_', '')}%"))
    if storage_class:
        filters.append(StorageObject.storage_class == storage_class)
    if category:
        filters.append(StorageObject.category == category)
    total = session.execute(select(func.count()).select_from(StorageObject).where(*filters)).scalar_one()
    col = SORTS[sort]
    objs = list(
        session.execute(
            select(StorageObject)
            .where(*filters)
            .order_by(col.desc().nulls_last() if order == "desc" else col.asc().nulls_first(), StorageObject.key)
            .offset(offset)
            .limit(limit)
        ).scalars()
    )
    recs = _latest_recs(session, [o.id for o in objs])
    policies = {p.id: p.key for p in session.execute(select(Policy)).scalars()}
    since30 = now_utc() - timedelta(days=30)
    freq = dict(
        session.execute(
            select(AccessEvent.object_id, func.count())
            .where(AccessEvent.object_id.in_([o.id for o in objs]), AccessEvent.event_time >= since30)
            .group_by(AccessEvent.object_id)
        ).all()
    )
    items = []
    for o in objs:
        r = recs.get(o.id)
        items.append(
            row(o, OBJECT_FIELDS)
            | {
                "policy": policies.get(o.policy_id),
                "accesses_30d": int(freq.get(o.id, 0)),
                "recommendation": None
                if r is None
                else {"id": str(r.id), "outcome": r.outcome, "status": r.status, "proposed_class": r.proposed_class},
            }
        )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "dataset": {"id": str(ds.id), "name": ds.name, "provenance": ds.provenance},
    }


@router.get("/objects/{object_id}")
def object_detail(request: Request, object_id: uuid.UUID, session: DB) -> dict[str, Any]:
    o = session.get(StorageObject, object_id)
    if o is None or not visible(session, request, o):
        raise HTTPException(status_code=404, detail="object not found")
    policy = session.get(Policy, o.policy_id) if o.policy_id else None
    fc = session.get(ObjectForecast, o.id)
    recs = (
        session.execute(
            select(Recommendation)
            .where(Recommendation.object_id == o.id)
            .order_by(Recommendation.created_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    ops = (
        session.execute(
            select(MigrationOperation)
            .where(MigrationOperation.object_id == o.id)
            .order_by(MigrationOperation.requested_at.desc())
        )
        .scalars()
        .all()
    )
    audits = session.execute(
        select(AuditLog).where(AuditLog.target_id == str(o.id)).order_by(AuditLog.id.desc()).limit(20)
    ).scalars()
    return {
        "object": row(o, OBJECT_FIELDS) | {"profile_ground_truth": o.profile},
        "policy": None if policy is None else row(policy, ("id", "key", "description", "rules", "version")),
        "forecast": None
        if fc is None
        else row(fc, ("model_version", "as_of", "p7", "p30", "expected_30", "uncertainty", "features")),
        "recommendations": [
            row(
                r,
                (
                    "id",
                    "created_at",
                    "outcome",
                    "status",
                    "trigger",
                    "current_class",
                    "proposed_class",
                    "savings",
                    "explanation",
                    "reason_codes",
                ),
            )
            for r in recs
        ],
        "operations": [
            row(
                op,
                (
                    "id",
                    "kind",
                    "from_class",
                    "to_class",
                    "simulated",
                    "status",
                    "cost",
                    "details",
                    "requested_at",
                    "completed_at",
                ),
            )
            for op in ops
        ],
        "audit": [row(a, ("id", "occurred_at", "action", "actor_label", "outcome", "details")) for a in audits],
    }


@router.get("/objects/{object_id}/history")
def object_history(
    request: Request, object_id: uuid.UUID, session: DB, days: int = Query(90, ge=7, le=365)
) -> dict[str, Any]:
    o = session.get(StorageObject, object_id)
    if o is None or not visible(session, request, o):
        raise HTTPException(status_code=404, detail="object not found")
    end = now_utc().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    counts = daily_counts(session, [o], end=end, days=days)[0]
    start = end - timedelta(days=days)
    by_source = dict(
        session.execute(
            select(AccessEvent.source, func.count()).where(AccessEvent.object_id == o.id).group_by(AccessEvent.source)
        ).all()
    )
    return {
        "days": [(start + timedelta(days=i)).date().isoformat() for i in range(days)],
        "counts": [int(c) for c in counts],
        "events_by_source": by_source,
    }


class WhatIfRequest(Strict):
    extra_accesses: int = Field(..., ge=1, le=200)


@router.post("/objects/{object_id}/what-if")
def what_if(object_id: uuid.UUID, body: WhatIfRequest, request: Request, session: DB) -> dict[str, Any]:
    """Isolated sandbox for every user: re-run the decision as if N more accesses happened today.
    The transaction is rolled back, so shared data and other users are never affected."""
    o = session.get(StorageObject, object_id)
    if o is None or not visible(session, request, o):
        raise HTTPException(status_code=404, detail="object not found")
    try:
        return intelligence.what_if_accesses(session, o, body.extra_accesses)
    finally:
        session.rollback()


@router.post("/objects/{object_id}/restore")
def restore(object_id: uuid.UUID, request: Request, session: DB, actor: Actor) -> dict[str, Any]:
    try:
        result = intelligence.request_restore(session, object_id, actor=actor, live_mode=is_live(request))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except intelligence.IntelligenceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    session.commit()
    return result


# --------------------------------------------------------------------------- events & simulator
EVENT_FIELDS = ("id", "event_time", "ingested_at", "source", "operation", "bytes", "provenance")


@router.get("/events")
def recent_events(
    request: Request,
    session: DB,
    after_id: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    object_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    q = (
        select(AccessEvent, StorageObject.key, StorageObject.storage_class)
        .join(StorageObject)
        .where(AccessEvent.id > after_id)
    )
    if object_id:
        q = q.where(AccessEvent.object_id == object_id)
    if after_id == 0:
        q = q.where(AccessEvent.source != "synthetic_history")
    if demo_only(request):
        q = q.where(StorageObject.dataset_id.in_(select(Dataset.id).where(Dataset.is_demo.is_(True))))
    rows_ = session.execute(q.order_by(AccessEvent.id.desc()).limit(limit)).all()
    return {
        "items": [
            row(e, EVENT_FIELDS) | {"object_id": str(e.object_id), "key": k, "storage_class": c} for e, k, c in rows_
        ]
    }


@router.get("/events/stats")
def event_stats(session: DB) -> dict[str, Any]:
    now = now_utc()
    by_source = dict(session.execute(select(AccessEvent.source, func.count()).group_by(AccessEvent.source)).all())
    last_min = session.execute(
        select(func.count())
        .select_from(AccessEvent)
        .where(AccessEvent.source != "synthetic_history", AccessEvent.ingested_at >= now - timedelta(minutes=1))
    ).scalar_one()
    delay = session.execute(
        select(func.avg(func.extract("epoch", AccessEvent.ingested_at - AccessEvent.event_time))).where(
            AccessEvent.source == "live_simulator", AccessEvent.ingested_at >= now - timedelta(minutes=10)
        )
    ).scalar()
    pending = session.execute(
        select(func.count())
        .select_from(Job)
        .where(Job.job_type == "object.reevaluate", Job.status.in_(("queued", "running")))
    ).scalar_one()
    done = session.execute(
        select(func.count()).select_from(Job).where(Job.job_type == "object.reevaluate", Job.status == "succeeded")
    ).scalar_one()
    return {
        "by_source": by_source,
        "live_events_last_minute": last_min,
        "reevaluations_pending": pending,
        "reevaluations_completed": done,
        "mean_ingestion_delay_seconds_10min": None if delay is None else round(float(delay), 3),
        "label": "LIVE SYNTHETIC WORKLOAD — LOCAL SIMULATION",
    }


@router.post("/events")
def manual_event(body: EventRequest, session: DB, actor: Actor) -> dict[str, Any]:
    try:
        if body.count == 1:
            result = events.ingest(session, [{"object_id": body.object_id}], source="manual")
        else:
            result = events.burst(session, body.object_id, body.count, source="manual")
    except events.EventError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    session.commit()
    return result


def _sim_out(session: Session) -> dict[str, Any]:
    s = events.simulator_state(session)
    target = session.get(StorageObject, s.target_object_id) if s.target_object_id else None
    return row(s, ("running", "events_per_minute", "events_generated", "last_tick_at", "updated_at")) | {
        "target_object": None if target is None else {"id": str(target.id), "key": target.key},
        "label": "LIVE SYNTHETIC WORKLOAD — LOCAL SIMULATION",
    }


@router.get("/simulator")
def get_simulator(session: DB) -> dict[str, Any]:
    out = _sim_out(session)
    session.commit()
    return out


@router.put("/simulator")
def put_simulator(body: SimulatorUpdate, session: DB, actor: Actor) -> dict[str, Any]:
    target: Any = "unchanged"
    if body.clear_target:
        target = None
    elif body.target_object_id is not None:
        target = body.target_object_id
    try:
        events.update_simulator(
            session, running=body.running, events_per_minute=body.events_per_minute, target_object_id=target
        )
    except events.EventError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    audit.record(
        session,
        action="simulator.updated",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        details=body.model_dump(mode="json"),
    )
    session.commit()
    return _sim_out(session)


@router.post("/simulator/burst")
def sim_burst(body: EventRequest, session: DB, actor: Actor) -> dict[str, Any]:
    try:
        result = events.burst(session, body.object_id, body.count)
    except events.EventError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    audit.record(
        session,
        action="simulator.burst",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="object",
        target_id=str(body.object_id),
        details={"count": body.count},
    )
    session.commit()
    return result


# --------------------------------------------------------------------------- dashboard & audit
@router.get("/dashboard/summary")
def dashboard(request: Request, session: DB) -> dict[str, Any]:
    ds = active_dataset(session, demo_only=demo_only(request))
    if ds is None:
        return {"dataset": None}
    base = StorageObject.dataset_id == ds.id
    n, volume = session.execute(
        select(func.count(), func.coalesce(func.sum(StorageObject.size_bytes), 0)).where(base)
    ).one()
    dist = [
        {"storage_class": c, "objects": k, "bytes": int(b)}
        for c, k, b in session.execute(
            select(StorageObject.storage_class, func.count(), func.sum(StorageObject.size_bytes))
            .where(base)
            .group_by(StorageObject.storage_class)
        ).all()
    ]
    ev = dict(
        session.execute(
            select(AccessEvent.source, func.count()).join(StorageObject).where(base).group_by(AccessEvent.source)
        ).all()
    )
    recq = (
        select(Recommendation.outcome, Recommendation.status, func.count(), func.sum(Recommendation.savings))
        .join(StorageObject)
        .where(base, Recommendation.status.in_(("pending", "informational")))
        .group_by(Recommendation.outcome, Recommendation.status)
    )
    outcomes = {f"{o}": {"count": c, "savings": str(s or 0)} for o, _st, c, s in session.execute(recq).all()}
    executed = session.execute(
        select(func.count(), func.coalesce(func.sum(MigrationOperation.cost), 0))
        .join(StorageObject)
        .where(base, MigrationOperation.kind == "transition")
    ).one()
    mv = session.execute(select(ModelVersion).where(ModelVersion.is_active.is_(True))).scalar_one_or_none()
    recent = session.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(8)).scalars()
    horizon = 90
    return {
        "dataset": row(ds, ("id", "name", "provenance", "is_demo", "reference_time")),
        "objects": n,
        "total_bytes": int(volume),
        "class_distribution": dist,
        "events": {"by_source": ev, "total": sum(ev.values())},
        "recommendations": outcomes,
        "potential_savings_horizon_usd": outcomes.get("TRANSITION", {}).get("savings", "0"),
        "savings_horizon_days": horizon,
        "simulated_migrations": {"count": executed[0], "simulated_cost_usd": ser(executed[1])},
        "model": None
        if mv is None
        else {
            "version": mv.version,
            "selected": mv.selected,
            "created_at": ser(mv.created_at),
            "p30_test": mv.metrics.get("p30", {}).get("selected_calibrated_test", {}),
            "p7_test": mv.metrics.get("p7", {}).get("selected_calibrated_test", {}),
        },
        "recent_activity": [
            row(a, ("occurred_at", "action", "actor_label", "outcome", "target_type", "target_id")) for a in recent
        ],
        "labels": {
            "data": "SYNTHETIC" if ds.provenance == "SYNTHETIC" else ds.provenance,
            "costs": "SIMULATED with demonstration pricing assumptions (not verified AWS prices)",
            "savings": "ESTIMATED expected savings over the policy horizon, not measured",
        },
    }


@router.get("/audit-logs", dependencies=[Depends(require_admin)])
def audit_logs(session: DB, page: int = 1, page_size: int = 50, action: str | None = None) -> dict[str, Any]:
    offset, limit = page_params(page, page_size)
    filters = [AuditLog.action.ilike(f"{action}%")] if action else []
    total = session.execute(select(func.count()).select_from(AuditLog).where(*filters)).scalar_one()
    items = session.execute(
        select(AuditLog).where(*filters).order_by(AuditLog.id.desc()).offset(offset).limit(limit)
    ).scalars()
    return {
        "total": total,
        "items": [
            row(
                a,
                (
                    "id",
                    "occurred_at",
                    "actor_type",
                    "actor_label",
                    "action",
                    "target_type",
                    "target_id",
                    "outcome",
                    "details",
                ),
            )
            for a in items
        ],
    }


_ = or_
