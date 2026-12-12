"""Readiness against a real PostgreSQL database (spec 01 Requirement 3)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app

pytestmark = pytest.mark.integration

# Closed port on localhost: the driver fails fast with a real connection error.
UNREACHABLE_DB_URL = (
    "postgresql+psycopg://archivaliq:not-a-real-password@127.0.0.1:1/archivaliq_test"
)


def _insert_heartbeat(engine, worker_id: str, age_seconds: float, status: str = "running") -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO worker_heartbeats "
                "(worker_id, hostname, pid, version, status, last_seen_at) "
                "VALUES (:id, 'test-host', 1, '0.1.0', :status, "
                "now() - make_interval(secs => :age))"
            ),
            {"id": worker_id, "status": status, "age": age_seconds},
        )


@pytest.fixture
def client_factory(make_settings, test_database_url, session_factory):
    clients = []

    def factory(**overrides):
        values = {"database_url": test_database_url, "worker_stale_after_seconds": 45}
        values.update(overrides)
        client = TestClient(create_app(make_settings(**values)))
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for c in clients:
        c.__exit__(None, None, None)


def test_ready_when_database_migrated_and_worker_fresh(client_factory, migrated_engine):
    _insert_heartbeat(migrated_engine, "w-fresh", age_seconds=2)
    response = client_factory().get("/api/v1/health/ready")
    body = response.json()
    assert response.status_code == 200, body
    assert body["status"] == "ready"
    checks = body["checks"]
    assert checks["database"]["status"] == "ok"
    assert checks["database"]["latency_ms"] >= 0
    assert checks["migrations"]["current_revision"] == checks["migrations"]["head_revision"]
    assert checks["worker"]["status"] == "ok"
    assert checks["worker"]["active_workers"] == 1
    assert 0 <= checks["worker"]["age_seconds"] < 45
    assert checks["worker"]["last_heartbeat_at"].endswith("Z")
    assert body["checked_at"].endswith("Z")
    assert checks["job_queue"]["counts"]["queued"] == 0
    assert body["app"]["operating_mode"] == "local"


def test_worker_missing_makes_not_ready(client_factory):
    response = client_factory().get("/api/v1/health/ready")
    assert response.status_code == 503
    worker = response.json()["checks"]["worker"]
    assert worker["status"] == "missing"
    assert worker["last_heartbeat_at"] is None


def test_stale_worker_makes_not_ready(client_factory, migrated_engine):
    _insert_heartbeat(migrated_engine, "w-old", age_seconds=600)
    body = client_factory().get("/api/v1/health/ready").json()
    assert body["status"] == "not_ready"
    assert body["checks"]["worker"]["status"] == "stale"
    assert body["checks"]["worker"]["age_seconds"] >= 600
    assert body["checks"]["worker"]["active_workers"] == 0


def test_stopped_worker_is_not_counted(client_factory, migrated_engine):
    _insert_heartbeat(migrated_engine, "w-stopped", age_seconds=1, status="stopped")
    assert client_factory().get("/api/v1/health/ready").json()["checks"]["worker"]["status"] == (
        "missing"
    )


def test_worker_optional_when_configured(client_factory, migrated_engine):
    _insert_heartbeat(migrated_engine, "w-old", age_seconds=600)
    response = client_factory(worker_required_for_readiness=False).get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"]["worker"]["required"] is False


def test_pending_migration_makes_not_ready(client_factory, migrated_engine):
    _insert_heartbeat(migrated_engine, "w-fresh", age_seconds=1)
    with migrated_engine.begin() as conn:
        original = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        conn.execute(text("UPDATE alembic_version SET version_num = 'outdated_rev'"))
    try:
        response = client_factory().get("/api/v1/health/ready")
        assert response.status_code == 503
        mig = response.json()["checks"]["migrations"]
        assert mig["status"] == "pending"
        assert mig["current_revision"] == "outdated_rev"
    finally:
        with migrated_engine.begin() as conn:
            conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": original})


def test_unreachable_database_reports_unavailable_without_secrets(make_settings):
    app = create_app(make_settings(database_url=UNREACHABLE_DB_URL, db_connect_timeout_seconds=2))
    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["database"]["status"] == "unavailable"
    assert body["checks"]["migrations"]["status"] == "unknown"
    assert body["checks"]["worker"]["status"] == "unknown"
    assert "not-a-real-password" not in response.text
    assert "127.0.0.1:1" not in response.text
