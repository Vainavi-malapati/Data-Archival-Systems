"""Domain ORM models (migration 0002_domain): datasets, objects, events, policies, models,
forecasts, recommendations, simulated migrations, live simulator state and experiments.

Every data-bearing row carries `provenance` (SAMPLE / SYNTHETIC / HISTORICAL / LIVE_AWS).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models import _in, _ts

PROVENANCES = ("SAMPLE", "SYNTHETIC", "HISTORICAL", "LIVE_AWS")
CLASSES = ("STANDARD", "STANDARD_IA", "GLACIER")
EVENT_SOURCES = ("synthetic_history", "live_simulator", "manual", "csv_import")
OUTCOMES = ("KEEP", "TRANSITION", "DEFER", "BLOCKED")
REC_STATUSES = ("pending", "approved", "rejected", "executed", "superseded", "informational", "failed")
MONEY = Numeric(20, 6)


def _json(default: str = "'{}'::jsonb") -> Any:
    return mapped_column(JSONB, nullable=False, server_default=text(default))


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (CheckConstraint(_in("provenance", PROVENANCES), name="provenance_allowed"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    provenance: Mapped[str] = mapped_column(Text, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    manifest: Mapped[dict[str, Any]] = _json()
    reference_time: Mapped[datetime] = _ts()
    created_at: Mapped[datetime] = _ts()


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("datasets.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    prefixes: Mapped[list[str]] = _json("'[]'::jsonb")
    rules: Mapped[dict[str, Any]] = _json()
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class StorageObject(Base):
    __tablename__ = "storage_objects"
    __table_args__ = (
        CheckConstraint(_in("provenance", PROVENANCES), name="provenance_allowed"),
        CheckConstraint(_in("storage_class", CLASSES), name="storage_class_allowed"),
        CheckConstraint("size_bytes >= 0", name="size_non_negative"),
        UniqueConstraint("dataset_id", "key"),
        Index("ix_storage_objects_storage_class", "storage_class"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    key: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    profile: Mapped[str | None] = mapped_column(Text)  # synthetic ground truth; never a model feature
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_class: Mapped[str] = mapped_column(Text, nullable=False)
    object_created_at: Mapped[datetime] = _ts(default_now=False)
    class_since: Mapped[datetime] = _ts(default_now=False)
    last_migrated_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)
    migration_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    policy_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("policies.id", ondelete="SET NULL"))
    protected: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    provenance: Mapped[str] = mapped_column(Text, nullable=False)
    demo_role: Mapped[str | None] = mapped_column(Text)
    last_access_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)
    access_count: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = _ts()


class AccessEvent(Base):
    __tablename__ = "access_events"
    __table_args__ = (
        CheckConstraint(_in("provenance", PROVENANCES), name="provenance_allowed"),
        CheckConstraint(_in("source", EVENT_SOURCES), name="source_allowed"),
        CheckConstraint(_in("operation", ("GET", "HEAD")), name="operation_allowed"),
        UniqueConstraint("source", "source_event_id"),
        Index("ix_access_events_object_id_event_time", "object_id", "event_time"),
        Index("ix_access_events_ingested_at", "ingested_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    object_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("storage_objects.id", ondelete="CASCADE"), nullable=False
    )
    event_time: Mapped[datetime] = _ts(default_now=False)
    ingested_at: Mapped[datetime] = _ts()
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_event_id: Mapped[str] = mapped_column(Text, nullable=False)
    operation: Mapped[str] = mapped_column(Text, nullable=False)
    bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    provenance: Mapped[str] = mapped_column(Text, nullable=False)


class ModelVersion(Base):
    __tablename__ = "model_versions"

    version: Mapped[str] = mapped_column(Text, primary_key=True)
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("datasets.id", ondelete="CASCADE"))
    selected: Mapped[dict[str, Any]] = _json()
    metrics: Mapped[dict[str, Any]] = _json()
    params: Mapped[dict[str, Any]] = _json()
    feature_names: Mapped[list[str]] = _json("'[]'::jsonb")
    feature_schema_version: Mapped[str] = mapped_column(Text, nullable=False)
    artifact_path: Mapped[str] = mapped_column(Text, nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = _ts()


class ObjectForecast(Base):
    __tablename__ = "object_forecasts"

    object_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("storage_objects.id", ondelete="CASCADE"), primary_key=True
    )
    model_version: Mapped[str] = mapped_column(Text, nullable=False)
    as_of: Mapped[datetime] = _ts()
    p7: Mapped[float] = mapped_column(Float, nullable=False)
    p30: Mapped[float] = mapped_column(Float, nullable=False)
    expected_30: Mapped[float] = mapped_column(Float, nullable=False)
    uncertainty: Mapped[float | None] = mapped_column(Float)
    features: Mapped[dict[str, Any]] = _json()


class Recommendation(Base):
    __tablename__ = "recommendations"
    __table_args__ = (
        CheckConstraint(_in("outcome", OUTCOMES), name="outcome_allowed"),
        CheckConstraint(_in("status", REC_STATUSES), name="status_allowed"),
        Index("ix_recommendations_status", "status"),
        Index("ix_recommendations_object_id_created_at", "object_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    object_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("storage_objects.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = _ts()
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    trigger: Mapped[str] = mapped_column(Text, nullable=False)
    current_class: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_class: Mapped[str] = mapped_column(Text, nullable=False)
    p7: Mapped[float] = mapped_column(Float, nullable=False)
    p30: Mapped[float] = mapped_column(Float, nullable=False)
    expected_accesses: Mapped[float] = mapped_column(Float, nullable=False)
    uncertainty: Mapped[float | None] = mapped_column(Float)
    cost_current: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    cost_proposed: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    savings: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    savings_pct: Mapped[float | None] = mapped_column(Float)
    reason_codes: Mapped[list[str]] = _json("'[]'::jsonb")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    receipt: Mapped[dict[str, Any]] = _json()
    model_version: Mapped[str] = mapped_column(Text, nullable=False)
    pricing_version: Mapped[str] = mapped_column(Text, nullable=False)
    policy_key: Mapped[str] = mapped_column(Text, nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = _ts(default_now=False)
    decided_by: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)
    decision_note: Mapped[str | None] = mapped_column(Text)


class MigrationOperation(Base):
    __tablename__ = "migration_operations"
    __table_args__ = (
        CheckConstraint(_in("kind", ("transition", "restore")), name="kind_allowed"),
        CheckConstraint(_in("status", ("completed", "in_progress", "failed")), name="status_allowed"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    object_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("storage_objects.id", ondelete="CASCADE"), nullable=False
    )
    recommendation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("recommendations.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    from_class: Mapped[str] = mapped_column(Text, nullable=False)
    to_class: Mapped[str] = mapped_column(Text, nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    status: Mapped[str] = mapped_column(Text, nullable=False)
    cost: Mapped[Decimal] = mapped_column(MONEY, nullable=False, server_default=text("0"))
    details: Mapped[dict[str, Any]] = _json()
    requested_at: Mapped[datetime] = _ts()
    completed_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)


class SimulatorState(Base):
    __tablename__ = "simulator_state"
    __table_args__ = (CheckConstraint("id = 1", name="singleton"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    running: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    events_per_minute: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("30"))
    target_object_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("storage_objects.id", ondelete="SET NULL")
    )
    events_generated: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    last_tick_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)
    updated_at: Mapped[datetime] = _ts()


class Experiment(Base):
    __tablename__ = "experiments"
    __table_args__ = (
        CheckConstraint(_in("status", ("queued", "running", "succeeded", "failed")), name="status_allowed"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'queued'"))
    config: Mapped[dict[str, Any]] = _json()
    results: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()
    finished_at: Mapped[datetime | None] = _ts(nullable=True, default_now=False)
