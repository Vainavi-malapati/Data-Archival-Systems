"""Models, forecasts, recommendations, policies, cost simulation and experiments endpoints."""

from __future__ import annotations

import re
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.data import visible as data_visible
from app.api.v1.deps import db, is_live, page_params, require_local_demo, row, ser
from app.auth import demo_only
from app.db.domain import (
    Experiment,
    ModelVersion,
    ObjectForecast,
    Policy,
    Recommendation,
    StorageObject,
)
from app.db.models import Job
from app.jobs import queue
from app.services import audit, intelligence
from app.services.common import active_dataset, artifacts_dir, now_utc, pricing
from archival_core import STORAGE_CLASSES
from archival_core.cost import compare_classes
from archival_core.policy import PolicyRules

router = APIRouter()
DB = Annotated[Session, Depends(db)]
Actor = Annotated[str, Depends(require_local_demo)]
REC_FIELDS = (
    "id",
    "object_id",
    "created_at",
    "outcome",
    "status",
    "trigger",
    "current_class",
    "proposed_class",
    "p7",
    "p30",
    "expected_accesses",
    "uncertainty",
    "cost_current",
    "cost_proposed",
    "savings",
    "savings_pct",
    "reason_codes",
    "explanation",
    "model_version",
    "pricing_version",
    "policy_key",
    "policy_version",
    "expires_at",
    "decided_by",
    "decided_at",
    "decision_note",
)
_FILE_RE = re.compile(r"^[a-z0-9_]+\.(png|csv|json)$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Note(Strict):
    note: str | None = Field(None, max_length=500)


class PolicyUpdate(Strict):
    rules: dict[str, Any]
    description: str | None = Field(None, max_length=300)


class CostRequest(Strict):
    size_bytes: int = Field(..., ge=0, le=5 * 2**40)
    expected_accesses_per_30_days: float = Field(..., ge=0, le=1_000_000)
    horizon_days: int = Field(90, ge=1, le=365)
    current_class: str = "STANDARD"
    days_in_current_class: float = Field(365, ge=0, le=10_000)
    max_retrieval_delay_hours: float = Field(12, ge=0, le=1000)


class ExperimentRequest(Strict):
    name: str = Field("Baseline comparison", min_length=1, max_length=120)
    seeds: list[int] = Field(default_factory=lambda: [101, 102, 103], min_length=1, max_length=5)
    num_objects: int = Field(300, ge=50, le=500)
    days: int = Field(180, ge=150, le=365)


def _dataset(session: Session, request: Request):
    ds = active_dataset(session, demo_only=demo_only(request))
    if ds is None:
        raise HTTPException(status_code=409, detail="No dataset loaded. Generate the demo dataset first.")
    return ds


# --------------------------------------------------------------------------- models & forecasts
@router.get("/models")
def list_models(session: DB) -> dict[str, Any]:
    items = session.execute(select(ModelVersion).order_by(ModelVersion.created_at.desc())).scalars()
    return {
        "items": [
            row(
                m,
                (
                    "version",
                    "is_active",
                    "selected",
                    "metrics",
                    "params",
                    "feature_names",
                    "feature_schema_version",
                    "artifact_sha256",
                    "created_at",
                ),
            )
            for m in items
        ]
    }


@router.post("/models/train", status_code=202)
def train(request: Request, session: DB, actor: Actor) -> dict[str, Any]:
    ds = _dataset(session, request)
    job_id = queue.enqueue(session, "model.train", {"dataset_id": str(ds.id)}, priority=20)
    audit.record(
        session,
        action="model.training_requested",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        details={"job_id": str(job_id)},
    )
    session.commit()
    return {"job_id": str(job_id)}


@router.get("/forecasts")
def forecasts(
    request: Request,
    session: DB,
    sort: str = Query("p30", pattern="^(p7|p30|expected_30|uncertainty)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    ds = active_dataset(session, request)
    if ds is None:
        return {"total": 0, "items": []}
    offset, limit = page_params(page, page_size)
    col = getattr(ObjectForecast, sort)
    q = (
        select(ObjectForecast, StorageObject.key, StorageObject.storage_class)
        .join(StorageObject)
        .where(StorageObject.dataset_id == ds.id)
    )
    total = session.execute(select(func.count()).select_from(q.subquery())).scalar_one()
    rows_ = session.execute(q.order_by(col.desc() if order == "desc" else col.asc()).offset(offset).limit(limit)).all()
    return {
        "total": total,
        "items": [
            row(f, ("object_id", "model_version", "as_of", "p7", "p30", "expected_30", "uncertainty"))
            | {"key": k, "storage_class": c}
            for f, k, c in rows_
        ],
    }


# --------------------------------------------------------------------------- recommendations
@router.get("/recommendations")
def list_recommendations(
    request: Request,
    session: DB,
    outcome: str | None = None,
    status: str = "current",
    q: str = "",
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    ds = active_dataset(session, request)
    if ds is None:
        return {"items": [], "total": 0, "counts": {}}
    offset, limit = page_params(page, page_size)
    filters = [StorageObject.dataset_id == ds.id]
    if status == "current":
        filters.append(Recommendation.status.in_(("pending", "informational")))
    elif status != "all":
        filters.append(Recommendation.status == status)
    if outcome:
        filters.append(Recommendation.outcome == outcome)
    if q:
        filters.append(StorageObject.key.ilike(f"%{q.replace('%', '')}%"))
    base = select(Recommendation, StorageObject.key).join(StorageObject).where(*filters)
    total = session.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    rows_ = session.execute(
        base.order_by(Recommendation.savings.desc(), Recommendation.created_at.desc()).offset(offset).limit(limit)
    ).all()
    counts = dict(
        session.execute(
            select(Recommendation.outcome, func.count())
            .join(StorageObject)
            .where(StorageObject.dataset_id == ds.id, Recommendation.status.in_(("pending", "informational")))
            .group_by(Recommendation.outcome)
        ).all()
    )
    return {"total": total, "counts": counts, "items": [row(r, REC_FIELDS) | {"key": k} for r, k in rows_]}


@router.get("/recommendations/{rec_id}")
def get_recommendation(request: Request, rec_id: uuid.UUID, session: DB) -> dict[str, Any]:
    r = session.get(Recommendation, rec_id)
    o = session.get(StorageObject, r.object_id) if r else None
    if r is None or not data_visible(session, request, o):
        raise HTTPException(status_code=404, detail="recommendation not found")
    return row(r, REC_FIELDS) | {"key": o.key, "receipt": r.receipt}


@router.post("/recommendations/generate", status_code=202)
def regenerate(request: Request, session: DB, actor: Actor) -> dict[str, Any]:
    ds = _dataset(session, request)
    job_id = queue.enqueue(
        session, "recommendations.generate", {"dataset_id": str(ds.id), "trigger": "manual"}, priority=20
    )
    session.commit()
    return {"job_id": str(job_id)}


@router.post("/recommendations/{rec_id}/approve")
def approve(rec_id: uuid.UUID, request: Request, session: DB, actor: Actor) -> dict[str, Any]:
    try:
        result = intelligence.approve(session, rec_id, actor=actor, live_mode=is_live(request))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except intelligence.IntelligenceError as exc:
        session.commit()
        raise HTTPException(status_code=409, detail=str(exc)) from None
    session.commit()
    return result


@router.post("/recommendations/{rec_id}/reject")
def reject(rec_id: uuid.UUID, body: Note, session: DB, actor: Actor) -> dict[str, Any]:
    try:
        intelligence.reject(session, rec_id, actor=actor, note=body.note)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except intelligence.IntelligenceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    session.commit()
    return {"status": "rejected"}


# --------------------------------------------------------------------------- policies
def _policy_out(session: Session, p: Policy) -> dict[str, Any]:
    n = session.execute(
        select(func.count()).select_from(StorageObject).where(StorageObject.policy_id == p.id)
    ).scalar_one()
    return row(p, ("id", "key", "description", "prefixes", "rules", "version", "updated_at")) | {"objects": n}


def _validate_rules(p: Policy, rules: dict[str, Any]) -> PolicyRules:
    try:
        return PolicyRules.from_dict(p.key, p.version + 1, rules)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"invalid policy: {exc}") from None


@router.get("/policies")
def list_policies(session: DB) -> dict[str, Any]:
    return {
        "items": [_policy_out(session, p) for p in session.execute(select(Policy).order_by(Policy.key)).scalars()],
        "storage_classes": list(STORAGE_CLASSES),
        "retrieval_delay_hours": {k: c.retrieval_delay_hours for k, c in pricing().classes.items()},
    }


@router.post("/policies/{policy_id}/preview")
def preview_policy(request: Request, policy_id: uuid.UUID, body: PolicyUpdate, session: DB) -> dict[str, Any]:
    """What-if: decisions for this policy's objects under current vs proposed rules. Nothing is saved."""
    p = session.get(Policy, policy_id)
    if p is None:
        raise HTTPException(status_code=404, detail="policy not found")
    proposed = _validate_rules(p, body.rules)
    ds = _dataset(session, request)
    objs = list(
        session.execute(
            select(StorageObject).where(StorageObject.policy_id == p.id, StorageObject.dataset_id == ds.id).limit(500)
        ).scalars()
    )
    before = intelligence._decisions(session, ds, objs)
    after = intelligence._decisions(session, ds, objs, rules_overrides={p.id: proposed})
    session.rollback()  # preview must not persist anything (including refreshed forecasts)

    def tally(ds_):
        t = {"KEEP": 0, "TRANSITION": 0, "DEFER": 0, "BLOCKED": 0}
        for _, d, _ in ds_:
            t[d.outcome] += 1
        return t

    changes = [
        {
            "key": o.key,
            "before": f"{b.outcome} → {b.proposed_class}",
            "after": f"{a.outcome} → {a.proposed_class}",
            "explanation_after": a.explanation,
        }
        for (o, b, _), (_, a, _) in zip(before, after, strict=True)
        if (b.outcome, b.proposed_class) != (a.outcome, a.proposed_class)
    ]
    return {
        "objects": len(objs),
        "before": tally(before),
        "after": tally(after),
        "changes": changes[:50],
        "changed_count": len(changes),
    }


@router.put("/policies/{policy_id}")
def update_policy(
    request: Request, policy_id: uuid.UUID, body: PolicyUpdate, session: DB, actor: Actor
) -> dict[str, Any]:
    p = session.get(Policy, policy_id, with_for_update=True)
    if p is None:
        raise HTTPException(status_code=404, detail="policy not found")
    validated = _validate_rules(p, body.rules)
    old = dict(p.rules)
    p.rules = {k: v for k, v in validated.as_dict().items() if k not in ("name", "version")}
    p.version += 1
    if body.description:
        p.description = body.description
    p.updated_at = now_utc()
    audit.record(
        session,
        action="policy.updated",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="policy",
        target_id=p.key,
        details={"version": p.version, "before": old, "after": p.rules},
    )
    ds = active_dataset(session, request)
    job_id = None
    if ds is not None:
        job_id = queue.enqueue(
            session, "recommendations.generate", {"dataset_id": str(ds.id), "trigger": "policy_change"}, priority=15
        )
    session.commit()
    return _policy_out(session, p) | {"regeneration_job_id": str(job_id) if job_id else None}


# --------------------------------------------------------------------------- cost
@router.get("/pricing")
def get_pricing() -> dict[str, Any]:
    return pricing().summary()


@router.post("/cost/simulate")
def simulate_cost(body: CostRequest) -> dict[str, Any]:
    if body.current_class not in STORAGE_CLASSES:
        raise HTTPException(status_code=422, detail=f"current_class must be one of {list(STORAGE_CLASSES)}")
    expected = body.expected_accesses_per_30_days * body.horizon_days / 30
    results = compare_classes(
        pricing=pricing(),
        size_bytes=body.size_bytes,
        current_class=body.current_class,
        days_in_current_class=body.days_in_current_class,
        horizon_days=body.horizon_days,
        expected_accesses=expected,
    )
    keep = next(r for r in results if r.storage_class == body.current_class).objective
    out = []
    for r in sorted(results, key=lambda x: x.objective):
        feasible = r.retrieval_delay_hours <= body.max_retrieval_delay_hours
        out.append(
            r.as_dict()
            | {
                "meets_retrieval_limit": feasible,
                "savings_vs_current": str(keep - r.objective),
                "display_name": pricing().cls(r.storage_class).display_name,
                "retrieval_delay_note": pricing().cls(r.storage_class).retrieval_delay_note,
            }
        )
    best = next((r for r in out if r["meets_retrieval_limit"]), None)
    return {
        "inputs": body.model_dump(),
        "expected_accesses_horizon": expected,
        "candidates": out,
        "best_feasible_class": best["storage_class"] if best else None,
        "pricing": {"version": pricing().version, "verified": pricing().verified, "label": pricing().label},
    }


# --------------------------------------------------------------------------- experiments
def _exp_out(e: Experiment, session: Session, full: bool = False) -> dict[str, Any]:
    job = session.get(Job, e.job_id) if e.job_id else None
    out = row(e, ("id", "name", "status", "config", "error", "created_at", "finished_at")) | {
        "progress": job.progress if job else None
    }
    if e.results:
        out["ranking"] = e.results.get("ranking_by_total_cost")
        out["files"] = e.results.get("files", [])
        if full:
            out["results"] = e.results
    return out


@router.get("/experiments")
def list_experiments(session: DB) -> dict[str, Any]:
    items = session.execute(select(Experiment).order_by(Experiment.created_at.desc()).limit(20)).scalars()
    return {"items": [_exp_out(e, session) for e in items]}


@router.post("/experiments", status_code=202)
def create_experiment(body: ExperimentRequest, session: DB, actor: Actor) -> dict[str, Any]:
    running = session.execute(
        select(func.count()).select_from(Experiment).where(Experiment.status.in_(("queued", "running")))
    ).scalar_one()
    if running:
        raise HTTPException(status_code=409, detail="An experiment is already running; wait for it to finish")
    cfg = {"seeds": body.seeds, "num_objects": body.num_objects, "days": body.days}
    e = Experiment(name=body.name, config=cfg)
    session.add(e)
    session.flush()
    e.job_id = queue.enqueue(session, "experiment.run", {"experiment_id": str(e.id)}, priority=50, max_attempts=1)
    audit.record(
        session,
        action="experiment.started",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="experiment",
        target_id=str(e.id),
        details=cfg,
    )
    session.commit()
    return _exp_out(e, session)


@router.get("/experiments/{exp_id}")
def get_experiment(exp_id: uuid.UUID, session: DB) -> dict[str, Any]:
    e = session.get(Experiment, exp_id)
    if e is None:
        raise HTTPException(status_code=404, detail="experiment not found")
    return _exp_out(e, session, full=True)


@router.get("/experiments/{exp_id}/files/{name}")
def experiment_file(exp_id: uuid.UUID, name: str) -> FileResponse:
    if not _FILE_RE.fullmatch(name):
        raise HTTPException(status_code=404, detail="file not found")
    path = artifacts_dir() / "experiments" / str(exp_id) / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="file not found")
    media = {"png": "image/png", "csv": "text/csv", "json": "application/json"}[name.rsplit(".", 1)[1]]
    return FileResponse(path, media_type=media, filename=name if not name.endswith(".png") else None)


_ = ser
