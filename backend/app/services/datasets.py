"""Dataset generation, CSV import and demo reset (FR-DATA-001..006).

Synthetic history is written through the same `access_events` table as live events, with
source `synthetic_history`. Reset deletes only datasets flagged `is_demo` (and, through
cascading foreign keys, their objects, events, forecasts, recommendations and operations).
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime
from typing import Any

import numpy as np
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from app.db.domain import AccessEvent, Dataset, ModelVersion, Policy, SimulatorState, StorageObject
from app.services import audit
from app.services.common import DAY, now_utc
from archival_core.defaults import DEFAULT_POLICIES, match_policy
from archival_core.workload import WorkloadConfig, event_times_for_day, generate_workload

MAX_CSV_BYTES = 5 * 1024 * 1024
CSV_COLUMNS = ("object_key", "size_bytes", "storage_class", "object_created_at", "event_time")


class DatasetError(ValueError):
    pass


def _ensure_policies(session: Session, dataset_id: uuid.UUID | None) -> dict[str, Policy]:
    existing = {p.key: p for p in session.execute(select(Policy)).scalars()}
    for key, spec in DEFAULT_POLICIES.items():
        if key not in existing:
            p = Policy(
                key=key,
                description=spec["description"],
                prefixes=spec["prefixes"],
                rules=spec["rules"],
                dataset_id=dataset_id,
            )
            session.add(p)
            existing[key] = p
    session.flush()
    return existing


def _refresh_object_stats(session: Session, dataset_id: uuid.UUID) -> None:
    stats = (
        select(AccessEvent.object_id, func.count().label("n"), func.max(AccessEvent.event_time).label("last"))
        .join(StorageObject, StorageObject.id == AccessEvent.object_id)
        .where(StorageObject.dataset_id == dataset_id)
        .group_by(AccessEvent.object_id)
        .subquery()
    )
    session.execute(
        update(StorageObject)
        .where(StorageObject.id == stats.c.object_id)
        .values(access_count=stats.c.n, last_access_at=stats.c.last)
    )


def generate_demo_dataset(session: Session, config: WorkloadConfig, *, actor: str = "demo-admin") -> dict[str, Any]:
    """Generate and persist a synthetic dataset. Refuses if a demo dataset already exists."""
    if session.execute(select(Dataset.id).where(Dataset.is_demo.is_(True))).first():
        raise DatasetError("A demonstration dataset already exists. Reset demo data first.")
    workload = generate_workload(config)
    reference = now_utc().replace(hour=0, minute=0, second=0, microsecond=0)
    days = config.days

    def at_day(d: float) -> datetime:
        return reference - (days - d) * DAY

    manifest = workload.manifest()
    manifest.update(
        {
            "reference_time": reference.isoformat(),
            "generated_at": now_utc().isoformat(),
            "pricing_note": "costs are simulated with demonstration pricing assumptions",
        }
    )
    ds = Dataset(
        name=f"Synthetic demo workload (seed {config.seed})",
        provenance="SYNTHETIC",
        is_demo=True,
        manifest=manifest,
        reference_time=reference,
    )
    session.add(ds)
    session.flush()
    policies = _ensure_policies(session, ds.id)

    objects: list[StorageObject] = []
    for spec in workload.objects:
        policy_key = (
            spec.policy_key
            if spec.policy_key in policies
            else match_policy(spec.key, {k: p.prefixes for k, p in policies.items()})
        )
        o = StorageObject(
            dataset_id=ds.id,
            key=spec.key,
            category=spec.category,
            profile=spec.profile,
            size_bytes=spec.size_bytes,
            storage_class=spec.storage_class,
            object_created_at=at_day(spec.created_day),
            class_since=at_day(spec.class_since_day),
            last_migrated_at=None if spec.last_migrated_day is None else at_day(spec.last_migrated_day),
            migration_count=0 if spec.last_migrated_day is None else 1,
            policy_id=policies[policy_key].id,
            protected=spec.protected,
            provenance="SYNTHETIC",
            demo_role=spec.demo_role,
        )
        objects.append(o)
    session.add_all(objects)
    session.flush()

    rng = np.random.default_rng(config.seed + 7)
    rows: list[dict[str, Any]] = []
    for i, o in enumerate(objects):
        for d in np.flatnonzero(workload.counts[i]):
            base = at_day(int(d))
            for k, sec in enumerate(event_times_for_day(int(workload.counts[i, d]), rng)):
                rows.append(
                    {
                        "object_id": o.id,
                        "event_time": base + int(sec) * DAY / 86400,
                        "source": "synthetic_history",
                        "source_event_id": f"{ds.id}:{i}:{int(d)}:{k}",
                        "operation": "GET",
                        "bytes": o.size_bytes,
                        "provenance": "SYNTHETIC",
                    }
                )
    for start in range(0, len(rows), 5000):  # bounded batches
        session.execute(insert(AccessEvent), rows[start : start + 5000])
    _refresh_object_stats(session, ds.id)
    if session.get(SimulatorState, 1) is None:
        session.add(SimulatorState(id=1))
    audit.record(
        session,
        action="dataset.generated",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="dataset",
        target_id=str(ds.id),
        details={"seed": config.seed, "objects": len(objects), "events": len(rows), "provenance": "SYNTHETIC"},
    )
    return {"dataset_id": str(ds.id), "objects": len(objects), "events": len(rows)}


def reset_demo_data(session: Session, *, actor: str = "demo-admin") -> dict[str, int]:
    """Delete only demonstration datasets (cascade) and their policies/models. Audit logs are kept."""
    ids = list(session.execute(select(Dataset.id).where(Dataset.is_demo.is_(True))).scalars())
    sim = session.get(SimulatorState, 1)
    if sim is not None:
        sim.running = False
        sim.target_object_id = None
    n_models = n = 0
    if ids:
        n_models = session.execute(delete(ModelVersion).where(ModelVersion.dataset_id.in_(ids))).rowcount
        session.execute(delete(Policy).where(Policy.dataset_id.in_(ids)))
        n = session.execute(delete(Dataset).where(Dataset.id.in_(ids))).rowcount
    audit.record(
        session,
        action="dataset.demo_reset",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="dataset",
        details={"datasets_deleted": n, "models_deleted": n_models},
    )
    return {"datasets_deleted": n or 0, "models_deleted": n_models or 0}


def import_csv(session: Session, text: str, *, name: str, provenance: str, actor: str = "demo-admin") -> dict[str, Any]:
    """Import events from CSV with columns CSV_COLUMNS (one row per access event)."""
    if len(text.encode("utf8")) > MAX_CSV_BYTES:
        raise DatasetError(f"CSV exceeds {MAX_CSV_BYTES // (1024 * 1024)} MB")
    reader = csv.DictReader(io.StringIO(text))
    if tuple(reader.fieldnames or ()) != CSV_COLUMNS:
        raise DatasetError(f"CSV header must be exactly: {','.join(CSV_COLUMNS)}")
    objects: dict[str, dict[str, Any]] = {}
    events: list[tuple[str, datetime]] = []
    for n, row in enumerate(reader, start=2):
        try:
            key = row["object_key"].strip()
            size = int(row["size_bytes"])
            cls = row["storage_class"].strip().upper()
            created = datetime.fromisoformat(row["object_created_at"].replace("Z", "+00:00"))
            ev = datetime.fromisoformat(row["event_time"].replace("Z", "+00:00"))
        except (KeyError, ValueError) as exc:
            raise DatasetError(f"row {n}: {exc}") from None
        if not key or len(key) > 1024 or size < 0 or cls not in ("STANDARD", "STANDARD_IA", "GLACIER"):
            raise DatasetError(f"row {n}: invalid object_key, size_bytes or storage_class")
        if created.tzinfo is None or ev.tzinfo is None:
            raise DatasetError(f"row {n}: timestamps must include a UTC offset")
        if ev > now_utc():
            raise DatasetError(f"row {n}: event_time is in the future")
        objects.setdefault(key, {"size": size, "cls": cls, "created": created})
        events.append((key, ev))
    if not events:
        raise DatasetError("CSV contains no rows")
    first, last = min(e for _, e in events), max(e for _, e in events)
    days = max(30, int((now_utc() - first).total_seconds() // 86400) + 1)
    ds = Dataset(
        name=name[:200],
        provenance=provenance,
        is_demo=False,
        reference_time=now_utc(),
        manifest={
            "source_type": f"CSV import ({provenance})",
            "object_count": len(objects),
            "event_count": len(events),
            "observation_period_days": days,
            "time_range": [first.isoformat(), last.isoformat()],
            "known_limitations": ["User-supplied file; provenance as declared by the importer."],
        },
    )
    session.add(ds)
    session.flush()
    policies = _ensure_policies(session, None)
    prefixes = {k: p.prefixes for k, p in policies.items()}
    rows_by_key = {}
    for key, meta in objects.items():
        pk = match_policy(key, prefixes)
        o = StorageObject(
            dataset_id=ds.id,
            key=key,
            category=key.split("/", 1)[0] or "other",
            size_bytes=meta["size"],
            storage_class=meta["cls"],
            object_created_at=meta["created"],
            class_since=meta["created"],
            policy_id=policies[pk].id,
            protected=policies[pk].rules.get("protected", False),
            provenance=provenance,
        )
        session.add(o)
        rows_by_key[key] = o
    session.flush()
    session.execute(
        insert(AccessEvent),
        [
            {
                "object_id": rows_by_key[k].id,
                "event_time": t,
                "source": "csv_import",
                "source_event_id": f"{ds.id}:{i}",
                "operation": "GET",
                "bytes": rows_by_key[k].size_bytes,
                "provenance": provenance,
            }
            for i, (k, t) in enumerate(events)
        ],
    )
    _refresh_object_stats(session, ds.id)
    audit.record(
        session,
        action="dataset.imported",
        outcome="success",
        actor_type="user",
        actor_label=actor,
        target_type="dataset",
        target_id=str(ds.id),
        details={"objects": len(objects), "events": len(events)},
    )
    return {"dataset_id": str(ds.id), "objects": len(objects), "events": len(events)}
