"""Shared service helpers: pricing, policy rules, artifact paths and daily-count matrices."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.domain import AccessEvent, Dataset, Policy, StorageObject
from archival_core.policy import PolicyRules
from archival_core.pricing import PricingModel, load_pricing

DAY = timedelta(days=1)
REPO_ROOT = Path(__file__).resolve().parents[3]


@lru_cache(maxsize=1)
def pricing() -> PricingModel:
    return load_pricing()


def artifacts_dir() -> Path:
    import os

    path = Path(os.environ.get("ARTIFACTS_DIR", str(REPO_ROOT / "artifacts")))
    path.mkdir(parents=True, exist_ok=True)
    return path


def now_utc() -> datetime:
    return datetime.now(UTC)


def rules_for(policy: Policy | None) -> PolicyRules:
    """Fail closed: an object without a valid policy gets a protected, deny-all rule set."""
    if policy is None:
        return PolicyRules(name="missing-policy", version=0, protected=True, allowed_classes=("STANDARD",))
    try:
        return PolicyRules.from_dict(policy.key, policy.version, policy.rules)
    except (TypeError, ValueError):
        return PolicyRules(
            name=f"{policy.key} (invalid)", version=policy.version, protected=True, allowed_classes=("STANDARD",)
        )


def active_dataset(session: Session, demo_only: bool = True) -> Dataset | None:
    """Newest dataset. demo_only (the safe default) restricts to synthetic demonstration datasets."""
    q = select(Dataset).order_by(Dataset.created_at.desc())
    if demo_only:
        q = q.where(Dataset.is_demo.is_(True))
    return session.execute(q.limit(1)).scalar_one_or_none()


def window_days(dataset: Dataset) -> int:
    return int(dataset.manifest.get("observation_period_days", 180))


def daily_counts(session: Session, objects: list[StorageObject], *, end: datetime, days: int) -> np.ndarray:
    """Access counts per object per UTC day for the `days` days ending at `end` (exclusive)."""
    index = {o.id: i for i, o in enumerate(objects)}
    counts = np.zeros((len(objects), days), dtype=np.int32)
    if not objects:
        return counts
    start = end - days * DAY
    day_expr = func.floor(func.extract("epoch", AccessEvent.event_time - start) / 86400).label("d")
    rows = session.execute(
        select(AccessEvent.object_id, day_expr, func.count())
        .where(AccessEvent.object_id.in_(list(index)), AccessEvent.event_time >= start, AccessEvent.event_time < end)
        .group_by(AccessEvent.object_id, day_expr)
    ).all()
    for oid, d, n in rows:
        d = int(d)
        if 0 <= d < days:
            counts[index[oid], d] = n
    return counts


def day_index(ts: datetime, end: datetime, days: int) -> float:
    return days - (end - ts).total_seconds() / 86400


def parse_uuid(value: str) -> uuid.UUID:
    return uuid.UUID(str(value))
