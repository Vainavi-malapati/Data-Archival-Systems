"""Event ingestion pipeline and the local live workload simulator (FR-EVT-001..008).

Every event, whether from the simulator, the manual controls or the API, goes through
`ingest`: validate -> deduplicate (unique source + source_event_id) -> persist -> update the
object's access history -> detect a significant change -> enqueue a rate-limited re-evaluation
job for the worker. Simulated events are labelled LIVE SYNTHETIC WORKLOAD, never AWS telemetry.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.domain import AccessEvent, Recommendation, SimulatorState, StorageObject
from app.jobs import queue
from app.services.common import active_dataset, now_utc

REEVALUATE_JOB = "object.reevaluate"
REEVALUATION_BUCKET_SECONDS = 10  # at most one re-evaluation per object per 10 s (rate limit)
BURST_THRESHOLD_24H = 5  # accesses in 24 h that count as a significant change
MAX_EVENTS_PER_REQUEST = 500
MAX_FUTURE_SKEW = timedelta(minutes=1)


class EventError(ValueError):
    pass


def ingest(
    session: Session, items: list[dict[str, Any]], *, source: str, provenance: str = "SYNTHETIC"
) -> dict[str, Any]:
    if len(items) > MAX_EVENTS_PER_REQUEST:
        raise EventError(f"at most {MAX_EVENTS_PER_REQUEST} events per request")
    now = now_utc()
    rejected: list[dict[str, Any]] = []
    valid: list[dict[str, Any]] = []
    ids = {i.get("object_id") for i in items}
    objects = {
        o.id: o
        for o in session.execute(select(StorageObject).where(StorageObject.id.in_([x for x in ids if x]))).scalars()
    }
    for n, item in enumerate(items):
        oid = item.get("object_id")
        when: datetime = item.get("event_time") or now
        op = item.get("operation", "GET")
        if oid not in objects:
            rejected.append({"index": n, "reason": "unknown object"})
        elif when.tzinfo is None:
            rejected.append({"index": n, "reason": "event_time must be timezone-aware"})
        elif when > now + MAX_FUTURE_SKEW:
            rejected.append({"index": n, "reason": "event_time is in the future"})
        elif op not in ("GET", "HEAD"):
            rejected.append({"index": n, "reason": "unsupported operation"})
        else:
            valid.append(
                {
                    "object_id": oid,
                    "event_time": when,
                    "source": source,
                    "source_event_id": str(item.get("source_event_id") or uuid.uuid4()),
                    "operation": op,
                    "bytes": objects[oid].size_bytes if op == "GET" else 0,
                    "provenance": provenance,
                }
            )
    inserted: list[tuple[uuid.UUID, datetime]] = []
    if valid:
        stmt = (
            pg_insert(AccessEvent)
            .values(valid)
            .on_conflict_do_nothing(index_elements=[AccessEvent.source, AccessEvent.source_event_id])
            .returning(AccessEvent.object_id, AccessEvent.event_time)
        )
        inserted = [tuple(r) for r in session.execute(stmt).all()]
    per_object: dict[uuid.UUID, list[datetime]] = {}
    for oid, t in inserted:
        per_object.setdefault(oid, []).append(t)
    triggered = []
    bucket = int(now.timestamp() // REEVALUATION_BUCKET_SECONDS)
    for oid, times in per_object.items():
        o = objects[oid]
        latest = max(times)
        session.execute(
            update(StorageObject)
            .where(StorageObject.id == oid)
            .values(
                access_count=StorageObject.access_count + len(times),
                last_access_at=func.greatest(func.coalesce(StorageObject.last_access_at, latest), latest),
            )
        )
        recent = session.execute(
            select(func.count())
            .select_from(AccessEvent)
            .where(AccessEvent.object_id == oid, AccessEvent.event_time >= now - timedelta(hours=24))
        ).scalar_one()
        colder_pending = session.execute(
            select(func.count())
            .select_from(Recommendation)
            .where(
                Recommendation.object_id == oid,
                Recommendation.status == "pending",
                Recommendation.proposed_class != "STANDARD",
            )
        ).scalar_one()
        reasons = []
        if o.storage_class != "STANDARD":
            reasons.append("access to an object in an archive or infrequent-access class")
        if recent >= BURST_THRESHOLD_24H:
            reasons.append(f"{recent} accesses in the last 24 h")
        if colder_pending:
            reasons.append("object has a pending archival recommendation")
        if reasons:
            queue.enqueue(
                session,
                REEVALUATE_JOB,
                {"object_id": str(oid), "reasons": reasons},
                priority=10,
                idempotency_key=f"reeval:{oid}:{bucket}",
            )
            triggered.append({"object_id": str(oid), "key": o.key, "reasons": reasons})
    return {
        "received": len(items),
        "inserted": len(inserted),
        "duplicates": len(valid) - len(inserted),
        "rejected": rejected,
        "reevaluation_triggered": triggered,
    }


# --------------------------------------------------------------------------- simulator
def simulator_state(session: Session) -> SimulatorState:
    state = session.get(SimulatorState, 1)
    if state is None:
        state = SimulatorState(id=1)
        session.add(state)
        session.flush()
    return state


def update_simulator(
    session: Session,
    *,
    running: bool | None = None,
    events_per_minute: int | None = None,
    target_object_id: uuid.UUID | str | None = "unchanged",
) -> SimulatorState:
    s = simulator_state(session)
    if events_per_minute is not None:
        if not 1 <= events_per_minute <= 600:
            raise EventError("events_per_minute must be between 1 and 600")
        s.events_per_minute = events_per_minute
    if target_object_id != "unchanged":
        if target_object_id is not None and session.get(StorageObject, target_object_id) is None:
            raise EventError("unknown target object")
        s.target_object_id = target_object_id
    if running is not None:
        s.running = running
        s.last_tick_at = now_utc()
    s.updated_at = now_utc()
    return s


def burst(session: Session, object_id: uuid.UUID, count: int, *, source: str = "live_simulator") -> dict[str, Any]:
    if not 1 <= count <= 200:
        raise EventError("burst count must be between 1 and 200")
    now = now_utc()
    rng = np.random.default_rng()
    # Burst events are stamped within the last second (ingestion delay stays realistic).
    offsets = np.sort(rng.integers(0, 1000, size=count))[::-1]
    result = ingest(
        session,
        [{"object_id": object_id, "event_time": now - timedelta(milliseconds=int(s))} for s in offsets],
        source=source,
    )
    simulator_state(session).events_generated += result["inserted"]
    return result


def tick(session: Session, rng: np.random.Generator) -> int:
    """Called by the worker about once per second; generates Poisson-distributed events."""
    s = session.get(SimulatorState, 1)
    if s is None or not s.running:
        return 0
    now = now_utc()
    elapsed = (now - (s.last_tick_at or now)).total_seconds()
    s.last_tick_at = now
    n = int(rng.poisson(max(0.0, min(elapsed, 10.0)) * s.events_per_minute / 60.0))
    if n == 0:
        return 0
    if s.target_object_id is not None:
        targets = [s.target_object_id] * n
    else:
        ds = active_dataset(session)
        if ds is None:
            return 0
        pool = list(
            session.execute(
                select(StorageObject.id).where(StorageObject.dataset_id == ds.id, StorageObject.access_count > 0)
            ).scalars()
        )
        if not pool:
            return 0
        targets = [pool[int(i)] for i in rng.integers(0, len(pool), size=n)]
    result = ingest(session, [{"object_id": t, "event_time": now} for t in targets], source="live_simulator")
    s.events_generated += result["inserted"]
    return result["inserted"]
