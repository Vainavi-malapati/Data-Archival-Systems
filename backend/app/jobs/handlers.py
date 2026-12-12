"""Production job handlers executed by the worker (registered in `HANDLERS`)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import update

from app.db.domain import Dataset, Experiment, Policy
from app.db.models import Job
from app.jobs.registry import Handler, JobContext, PermanentJobError
from app.services import datasets, experiments, intelligence
from app.services.common import active_dataset, now_utc
from archival_core.workload import WorkloadConfig


def _dataset(session, payload) -> Dataset:
    ds = (
        session.get(Dataset, uuid.UUID(payload["dataset_id"]))
        if payload.get("dataset_id")
        else active_dataset(session, demo_only=False)
    )
    if ds is None:
        raise PermanentJobError("no dataset available")
    return ds


def generate_demo(ctx: JobContext) -> dict[str, Any]:
    p = ctx.payload
    try:
        cfg = WorkloadConfig(
            seed=int(p.get("seed", 20261212)), num_objects=int(p.get("num_objects", 300)), days=int(p.get("days", 180))
        )
    except (TypeError, ValueError) as exc:
        raise PermanentJobError(str(exc)) from None
    with ctx.session_factory() as s, s.begin():
        try:
            result = datasets.generate_demo_dataset(s, cfg)
        except datasets.DatasetError as exc:
            raise PermanentJobError(str(exc)) from None
    if p.get("train", True):
        with ctx.session_factory() as s, s.begin():
            result["model"] = intelligence.train_model(s, _dataset(s, result))
    with ctx.session_factory() as s, s.begin():
        result["recommendations"] = intelligence.generate_recommendations(s, _dataset(s, result), trigger="batch")
    return result


def train_model(ctx: JobContext) -> dict[str, Any]:
    with ctx.session_factory() as s, s.begin():
        result = intelligence.train_model(s, _dataset(s, ctx.payload))
    if ctx.payload.get("regenerate", True):
        with ctx.session_factory() as s, s.begin():
            result["recommendations"] = intelligence.generate_recommendations(s, _dataset(s, ctx.payload))
    return result


def generate_recommendations(ctx: JobContext) -> dict[str, Any]:
    with ctx.session_factory() as s, s.begin():
        return intelligence.generate_recommendations(
            s, _dataset(s, ctx.payload), trigger=ctx.payload.get("trigger", "batch")
        )


def reevaluate_object(ctx: JobContext) -> dict[str, Any]:
    oid = uuid.UUID(ctx.payload["object_id"])
    with ctx.session_factory() as s, s.begin():
        from app.db.domain import StorageObject

        obj = s.get(StorageObject, oid)
        if obj is None:
            return {"skipped": "object no longer exists"}
        ds = s.get(Dataset, obj.dataset_id)
        result = intelligence.generate_recommendations(s, ds, object_ids=[oid], trigger="event")
        result["reasons"] = ctx.payload.get("reasons", [])
        return result


def run_experiment(ctx: JobContext) -> dict[str, Any]:
    exp_id = uuid.UUID(ctx.payload["experiment_id"])
    with ctx.session_factory() as s, s.begin():
        exp = s.get(Experiment, exp_id)
        if exp is None:
            raise PermanentJobError("experiment not found")
        exp.status = "running"
        config = dict(exp.config)
        policies = {p.key: {"rules": p.rules, "version": p.version} for p in s.query(Policy).all()} or None

    def progress(value: float) -> None:
        with ctx.session_factory() as s2, s2.begin():
            s2.execute(update(Job).where(Job.id == ctx.job_id).values(progress=round(value, 3)))

    try:
        results = experiments.run_experiment(str(exp_id), config, policies, progress)
    except Exception as exc:
        with ctx.session_factory() as s, s.begin():
            exp = s.get(Experiment, exp_id)
            exp.status, exp.error, exp.finished_at = "failed", f"{type(exc).__name__}: {exc}"[:2000], now_utc()
        raise PermanentJobError(str(exc)) from exc
    with ctx.session_factory() as s, s.begin():
        exp = s.get(Experiment, exp_id)
        exp.status, exp.finished_at = "succeeded", now_utc()
        exp.results = {k: v for k, v in results.items() if k not in ("runs", "daily_cost_first_seed")} | {
            "runs": results["runs"],
            "daily_cost_first_seed": results["daily_cost_first_seed"],
        }
    return {"experiment_id": str(exp_id), "ranking": results["ranking_by_total_cost"]}


HANDLERS: dict[str, Handler] = {
    "dataset.generate_demo": generate_demo,
    "model.train": train_model,
    "recommendations.generate": generate_recommendations,
    "object.reevaluate": reevaluate_object,
    "experiment.run": run_experiment,
}
