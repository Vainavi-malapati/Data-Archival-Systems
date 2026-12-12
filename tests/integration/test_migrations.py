"""Migration round trip and model/migration consistency (spec 01 Requirement 2)."""

from __future__ import annotations

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, pool, text

from alembic import command
from app.db.base import Base
from app.db.migrations import alembic_config, head_revision

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "alembic_version",
    "roles",
    "users",
    "password_reset_tokens",
    "audit_logs",
    "jobs",
    "worker_heartbeats",
    "datasets",
    "policies",
    "storage_objects",
    "access_events",
    "model_versions",
    "object_forecasts",
    "recommendations",
    "migration_operations",
    "simulator_state",
    "experiments",
}


def _snapshot(engine) -> dict:
    insp = inspect(engine)
    snap = {}
    for table in sorted(insp.get_table_names()):
        snap[table] = {
            "columns": [(c["name"], str(c["type"]), c["nullable"]) for c in insp.get_columns(table)],
            "indexes": sorted(i["name"] for i in insp.get_indexes(table)),
            "uniques": sorted(u["name"] for u in insp.get_unique_constraints(table)),
            "checks": sorted(c["name"] for c in insp.get_check_constraints(table)),
            "fks": sorted(f["name"] for f in insp.get_foreign_keys(table)),
        }
    return snap


def test_upgrade_downgrade_upgrade_round_trip(test_database_url, migrated_engine):
    cfg = alembic_config(test_database_url)
    cfg.attributes["configure_logger"] = False
    engine = create_engine(test_database_url, poolclass=pool.NullPool)
    try:
        first = _snapshot(engine)
        assert set(first) == EXPECTED_TABLES

        command.downgrade(cfg, "base")
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}

        command.upgrade(cfg, "head")
        assert _snapshot(engine) == first
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == (head_revision())
    finally:
        engine.dispose()


def test_roles_are_seeded(migrated_engine):
    with migrated_engine.connect() as conn:
        rows = conn.execute(text("SELECT id, name FROM roles ORDER BY id")).all()
    assert [tuple(r) for r in rows] == [(1, "administrator"), (2, "viewer")]


def test_all_timestamps_are_timezone_aware(migrated_engine):
    with migrated_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT table_name, column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = 'public' AND data_type LIKE 'timestamp%'"
            )
        ).all()
    assert rows, "expected timestamp columns"
    naive = [(t, c) for t, c, dt in rows if dt != "timestamp with time zone"]
    assert naive == []


def test_orm_models_match_migration(migrated_engine):
    with migrated_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == []


def test_check_constraints_are_enforced(migrated_engine):
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError), migrated_engine.begin() as conn:
        conn.execute(text("INSERT INTO jobs (id, job_type, status) VALUES (gen_random_uuid(), 'x', 'bogus')"))
    with pytest.raises(IntegrityError), migrated_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, display_name, role_id, auth_provider) "
                "VALUES (gen_random_uuid(), 'a@example.invalid', 'A', 2, 'local')"
            )
        )
