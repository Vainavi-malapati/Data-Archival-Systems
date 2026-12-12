"""Forecast training/inference, recommendation generation and simulated migration (FR-FCST, FR-REC, FR-EXEC).

All cloud operations here are SIMULATED: they update ArchivalIQ's own database only and never
call AWS. Live-mode execution is refused (FR-EXEC-001).
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.domain import (
    Dataset,
    MigrationOperation,
    ModelVersion,
    ObjectForecast,
    Policy,
    Recommendation,
    StorageObject,
)
from app.services import audit
from app.services.common import (
    DAY,
    artifacts_dir,
    daily_counts,
    day_index,
    now_utc,
    pricing,
    rules_for,
    window_days,
)
from archival_core.decision import TRANSITION, Decision, Forecast, decide
from archival_core.features import FEATURE_NAMES, compute_features, history_days
from archival_core.forecasting import HeuristicForecaster, train_forecaster
from archival_core.policy import ObjectContext

RECOMMENDATION_TTL = timedelta(days=7)


class IntelligenceError(ValueError):
    pass


# --------------------------------------------------------------------------- models
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _objects(session: Session, dataset: Dataset, ids: list[uuid.UUID] | None = None) -> list[StorageObject]:
    q = select(StorageObject).where(StorageObject.dataset_id == dataset.id).order_by(StorageObject.key)
    if ids is not None:
        q = q.where(StorageObject.id.in_(ids))
    return list(session.execute(q).scalars())


def train_model(session: Session, dataset: Dataset, *, seed: int = 42) -> dict[str, Any]:
    """Train on history ending at the dataset reference time (live events after it are unseen)."""
    objects = _objects(session, dataset)
    days = window_days(dataset)
    end = dataset.reference_time
    counts = daily_counts(session, objects, end=end, days=days)
    created = np.floor([day_index(o.object_created_at, end, days) for o in objects])
    sizes = np.array([o.size_bytes for o in objects], dtype=float)
    version = f"fc-{now_utc():%Y%m%d-%H%M%S}"
    bundle = train_forecaster(counts, created, sizes, version=version, seed=seed)
    root = artifacts_dir() / "models"
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{version}.joblib"
    joblib.dump(bundle, path, compress=3)
    sha = _sha256(path)
    session.execute(update(ModelVersion).values(is_active=False))
    session.add(
        ModelVersion(
            version=version,
            dataset_id=dataset.id,
            selected=bundle.selected,
            metrics=bundle.metrics,
            params=bundle.params,
            feature_names=list(bundle.feature_names),
            feature_schema_version=bundle.feature_schema_version,
            artifact_path=str(path.relative_to(artifacts_dir())),
            artifact_sha256=sha,
            is_active=True,
        )
    )
    audit.record(
        session,
        action="model.trained",
        outcome="success",
        actor_type="worker",
        target_type="model",
        target_id=version,
        details={"selected": bundle.selected, "rows": bundle.metrics["rows"]},
    )
    return {"version": version, "selected": bundle.selected, "rows": bundle.metrics["rows"]}


@lru_cache(maxsize=2)
def _load_bundle(path: str, sha: str):
    p = Path(path)
    if _sha256(p) != sha:  # SEC-ART-001: never load an artifact that does not match the registry
        raise IntelligenceError(f"model artifact checksum mismatch for {p.name}")
    return joblib.load(p)


def active_forecaster(session: Session):
    mv = session.execute(select(ModelVersion).where(ModelVersion.is_active.is_(True))).scalar_one_or_none()
    if mv is None:
        return HeuristicForecaster(), None
    root = artifacts_dir().resolve()
    path = (root / mv.artifact_path).resolve()
    if root not in path.parents:
        raise IntelligenceError("model artifact path escapes the artifacts directory")
    return _load_bundle(str(path), mv.artifact_sha256), mv


def forecast_objects(
    session: Session, dataset: Dataset, objects: list[StorageObject], extra_today: dict[uuid.UUID, int] | None = None
) -> dict[uuid.UUID, dict]:
    """Features as of now (window ending now) -> predictions; upsert object_forecasts."""
    if not objects:
        return {}
    model, _ = active_forecaster(session)
    now = now_utc()
    days = window_days(dataset)
    counts = daily_counts(session, objects, end=now, days=days)
    for i, o in enumerate(objects):  # hypothetical extra accesses today (what-if; never persisted)
        if extra_today and o.id in extra_today:
            counts[i, -1] += int(extra_today[o.id])
    created = np.floor([day_index(o.object_created_at, now, days) for o in objects])
    sizes = np.array([o.size_bytes for o in objects], dtype=float)
    X = compute_features(counts, days, created, sizes)
    preds = model.predict(X)
    hist = history_days(days, created)
    out = {}
    rows = []
    for i, o in enumerate(objects):
        f = {
            "p7": float(preds["p7"][i]),
            "p30": float(preds["p30"][i]),
            "expected_30": float(preds["expected_30"][i]),
            "uncertainty": float(preds["uncertainty"][i]),
            "model_version": model.version,
            "history_days": float(hist[i]),
            "features": {n: float(X[i, j]) for j, n in enumerate(FEATURE_NAMES)},
        }
        out[o.id] = f
        rows.append(
            {
                "object_id": o.id,
                "model_version": f["model_version"],
                "as_of": now,
                "p7": f["p7"],
                "p30": f["p30"],
                "expected_30": f["expected_30"],
                "uncertainty": f["uncertainty"],
                "features": f["features"],
            }
        )
    stmt = pg_insert(ObjectForecast).values(rows)
    session.execute(
        stmt.on_conflict_do_update(
            index_elements=[ObjectForecast.object_id],
            set_={
                c: stmt.excluded[c]
                for c in ("model_version", "as_of", "p7", "p30", "expected_30", "uncertainty", "features")
            },
        )
    )
    return out


# --------------------------------------------------------------------------- decisions
def _decisions(
    session: Session,
    dataset: Dataset,
    objects: list[StorageObject],
    rules_overrides: dict[uuid.UUID, Any] | None = None,
    extra_today: dict[uuid.UUID, int] | None = None,
) -> list[tuple[StorageObject, Decision, Policy | None]]:
    forecasts = forecast_objects(session, dataset, objects, extra_today)
    policies = {p.id: p for p in session.execute(select(Policy)).scalars()}
    now = now_utc()
    out = []
    for o in objects:
        f = forecasts[o.id]
        policy = policies.get(o.policy_id)
        rules = (rules_overrides or {}).get(o.policy_id) or rules_for(policy)
        ctx = ObjectContext(
            size_bytes=o.size_bytes,
            current_class=o.storage_class,
            days_in_current_class=(now - o.class_since).total_seconds() / 86400,
            days_since_last_migration=None
            if o.last_migrated_at is None
            else (now - o.last_migrated_at).total_seconds() / 86400,
            history_days=f["history_days"],
            protected=o.protected,
        )
        d = decide(
            object_key=o.key,
            ctx=ctx,
            forecast=Forecast(f["p7"], f["p30"], f["expected_30"], f["uncertainty"], f["model_version"]),
            pricing=pricing(),
            rules=rules,
            decided_at=now.isoformat(),
            unexpected_archive_access=o.storage_class != "STANDARD"
            and o.last_access_at is not None
            and o.last_access_at > o.class_since,
        )
        out.append((o, d, policy))
    return out


def generate_recommendations(
    session: Session, dataset: Dataset, *, object_ids: list[uuid.UUID] | None = None, trigger: str = "batch"
) -> dict[str, Any]:
    objects = _objects(session, dataset, object_ids)
    now = now_utc()
    summary: dict[str, int] = {"KEEP": 0, "TRANSITION": 0, "DEFER": 0, "BLOCKED": 0}
    changed = []
    for o, d, policy in _decisions(session, dataset, objects):
        prev = session.execute(
            select(Recommendation)
            .where(Recommendation.object_id == o.id, Recommendation.status.in_(("pending", "informational")))
            .order_by(Recommendation.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        session.execute(
            update(Recommendation)
            .where(Recommendation.object_id == o.id, Recommendation.status.in_(("pending", "informational")))
            .values(status="superseded")
        )
        rec = Recommendation(
            object_id=o.id,
            outcome=d.outcome,
            status="pending" if d.outcome == TRANSITION else "informational",
            trigger=trigger,
            current_class=d.current_class,
            proposed_class=d.proposed_class,
            p7=d.receipt["forecast"]["p7"],
            p30=d.receipt["forecast"]["p30"],
            expected_accesses=d.expected_accesses_horizon,
            uncertainty=d.receipt["forecast"]["uncertainty"],
            cost_current=d.cost_current.objective,
            cost_proposed=d.cost_proposed.objective,
            savings=d.savings,
            savings_pct=d.savings_pct,
            reason_codes=list(d.reason_codes),
            explanation=d.explanation,
            receipt=d.receipt,
            model_version=d.receipt["forecast"]["model_version"],
            pricing_version=pricing().version,
            policy_key=policy.key if policy else "missing-policy",
            policy_version=policy.version if policy else 0,
            expires_at=now + RECOMMENDATION_TTL,
        )
        session.add(rec)
        summary[d.outcome] += 1
        if prev is not None and (prev.outcome, prev.proposed_class) != (d.outcome, d.proposed_class):
            changed.append(
                {
                    "object_id": str(o.id),
                    "key": o.key,
                    "from": f"{prev.outcome}:{prev.proposed_class}",
                    "to": f"{d.outcome}:{d.proposed_class}",
                }
            )
    session.flush()
    if trigger == "event" and changed:
        for c in changed:
            audit.record(
                session,
                action="recommendation.reevaluated",
                outcome="success",
                actor_type="worker",
                target_type="object",
                target_id=c["object_id"],
                details=c,
            )
    return {"evaluated": len(objects), "outcomes": summary, "changed": changed}


def what_if_accesses(session: Session, obj: StorageObject, extra: int) -> dict[str, Any]:
    """Decision now vs. after `extra` hypothetical accesses today. Caller MUST roll back (nothing is saved)."""
    dataset = session.get(Dataset, obj.dataset_id)

    def summary(d: Decision) -> dict[str, Any]:
        f = d.receipt["forecast"]
        return {
            "outcome": d.outcome,
            "proposed_class": d.proposed_class,
            "p7": f["p7"],
            "p30": f["p30"],
            "expected_30": f["expected_30"],
            "savings": str(d.savings),
            "explanation": d.explanation,
            "reason_codes": list(d.reason_codes),
        }

    ((_, before, _),) = _decisions(session, dataset, [obj])
    ((_, after, _),) = _decisions(session, dataset, [obj], extra_today={obj.id: extra})
    return {
        "object_id": str(obj.id),
        "key": obj.key,
        "extra_accesses": extra,
        "before": summary(before),
        "after": summary(after),
        "changed": (before.outcome, before.proposed_class) != (after.outcome, after.proposed_class),
        "note": "What-if preview only: nothing was saved and no other user is affected.",
    }


def approve(session: Session, rec_id: uuid.UUID, *, actor: str, live_mode: bool) -> dict[str, Any]:
    """Revalidate, then execute a SIMULATED transition. Real AWS mutation is never performed."""
    if live_mode:
        raise IntelligenceError("Live AWS execution is not enabled in this build; only local simulation is available.")
    rec = session.get(Recommendation, rec_id, with_for_update=True)
    if rec is None:
        raise LookupError("recommendation not found")
    if rec.status != "pending" or rec.outcome != TRANSITION:
        raise IntelligenceError(
            f"recommendation is {rec.status} ({rec.outcome}); only pending transitions can be approved"
        )
    now = now_utc()
    if rec.expires_at < now:
        rec.status = "failed"
        rec.decision_note = "expired before approval"
        raise IntelligenceError("recommendation has expired; regenerate recommendations")
    obj = session.get(StorageObject, rec.object_id, with_for_update=True)
    dataset = session.get(Dataset, obj.dataset_id)
    if obj.storage_class != rec.current_class:
        rec.status = "failed"
        rec.decision_note = f"object state changed: now {obj.storage_class}"
        audit.record(
            session,
            action="migration.revalidation_failed",
            outcome="denied",
            actor_type="user",
            actor_label=actor,
            target_type="object",
            target_id=str(obj.id),
            details={"reason": rec.decision_note},
        )
        return {"executed": False, "reason": rec.decision_note}
    ((_, fresh, _),) = _decisions(session, dataset, [obj])
    if fresh.outcome != TRANSITION or fresh.proposed_class != rec.proposed_class:
        rec.status = "failed"
        rec.decision_note = f"revalidation now gives {fresh.outcome} -> {fresh.proposed_class}: {fresh.explanation}"
        audit.record(
            session,
            action="migration.revalidation_failed",
            outcome="denied",
            actor_type="user",
            actor_label=actor,
            target_type="object",
            target_id=str(obj.id),
            details={"reason": rec.decision_note},
        )
        return {"executed": False, "reason": rec.decision_note}
    cost = Decimal(fresh.cost_proposed.transition) + Decimal(fresh.cost_proposed.early_exit)
    op = MigrationOperation(
        object_id=obj.id,
        recommendation_id=rec.id,
        kind="transition",
        from_class=obj.storage_class,
        to_class=rec.proposed_class,
        simulated=True,
        status="completed",
        cost=cost,
        completed_at=now,
        details={"revalidated_explanation": fresh.explanation, "note": "SIMULATED: no AWS API call was made"},
    )
    session.add(op)
    obj.storage_class, obj.class_since, obj.last_migrated_at = rec.proposed_class, now, now
    obj.migration_count += 1
    rec.status, rec.decided_by, rec.decided_at = "executed", actor, now
    audit.record(
        session,
        action="migration.simulated",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="object",
        target_id=str(obj.id),
        details={
            "from": op.from_class,
            "to": op.to_class,
            "simulated_cost_usd": str(cost),
            "recommendation_id": str(rec.id),
            "simulated": True,
        },
    )
    session.flush()
    generate_recommendations(session, dataset, object_ids=[obj.id], trigger="post_migration")
    return {"executed": True, "operation_id": str(op.id), "from": op.from_class, "to": op.to_class, "cost": str(cost)}


def reject(session: Session, rec_id: uuid.UUID, *, actor: str, note: str | None) -> None:
    rec = session.get(Recommendation, rec_id, with_for_update=True)
    if rec is None:
        raise LookupError("recommendation not found")
    if rec.status != "pending":
        raise IntelligenceError(f"recommendation is {rec.status}; only pending recommendations can be rejected")
    rec.status, rec.decided_by, rec.decided_at, rec.decision_note = "rejected", actor, now_utc(), (note or "")[:500]
    audit.record(
        session,
        action="recommendation.rejected",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="recommendation",
        target_id=str(rec.id),
        details={"note": rec.decision_note},
    )


def request_restore(session: Session, object_id: uuid.UUID, *, actor: str, live_mode: bool) -> dict[str, Any]:
    if live_mode:
        raise IntelligenceError("Live AWS restore is not enabled in this build.")
    obj = session.get(StorageObject, object_id)
    if obj is None:
        raise LookupError("object not found")
    if obj.storage_class != "GLACIER":
        raise IntelligenceError("only objects in GLACIER require a restore")
    gb = Decimal(obj.size_bytes) / Decimal(2**30)
    p = pricing().cls("GLACIER")
    cost = p.get_per_1000 / 1000 + gb * p.retrieval_per_gb
    op = MigrationOperation(
        object_id=obj.id,
        kind="restore",
        from_class="GLACIER",
        to_class="GLACIER",
        simulated=True,
        status="in_progress",
        cost=cost,
        details={
            "simulated_completion_seconds": 30,
            "note": "SIMULATED restore, time-compressed to 30 s (AWS standard retrieval: 3-5 hours)",
        },
    )
    session.add(op)
    audit.record(
        session,
        action="restore.simulated_requested",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="object",
        target_id=str(obj.id),
        details={"simulated_cost_usd": str(cost)},
    )
    session.flush()
    return {"operation_id": str(op.id), "status": op.status}


def complete_due_restores(session: Session) -> int:
    now = now_utc()
    due = (
        session.execute(
            select(MigrationOperation).where(
                MigrationOperation.kind == "restore",
                MigrationOperation.status == "in_progress",
                MigrationOperation.requested_at <= now - timedelta(seconds=30),
            )
        )
        .scalars()
        .all()
    )
    for op in due:
        op.status, op.completed_at = "completed", now
        op.details = {**op.details, "restored_copy_available_until": (now + 2 * DAY).isoformat()}
        audit.record(
            session,
            action="restore.simulated_completed",
            outcome="success",
            actor_type="worker",
            target_type="object",
            target_id=str(op.object_id),
            details={"operation_id": str(op.id)},
        )
    return len(due)
