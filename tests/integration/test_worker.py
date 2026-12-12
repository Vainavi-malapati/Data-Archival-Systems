"""Worker heartbeat, job dispatch and audit trail (spec 01 Requirement 4).

Handlers below are test handlers injected through the Worker's handler registry
(the production registry is intentionally empty in spec 01).
"""

from __future__ import annotations

import threading
import time

import pytest
from sqlalchemy import select, text

from app.db.models import AuditLog, Job, WorkerHeartbeat
from app.jobs import queue
from app.jobs.registry import JobCancelled, PermanentJobError
from app.worker.runner import Worker

pytestmark = pytest.mark.integration


def _worker(session_factory, handlers=None, **kw) -> Worker:
    params = {"heartbeat_interval": 0.2, "poll_interval": 0.05, "lock_timeout_seconds": 900}
    params.update(kw)
    return Worker(session_factory, handlers=handlers or {}, **params)


def _enqueue(session_factory, job_type, payload=None):
    with session_factory() as s, s.begin():
        return queue.enqueue(s, job_type, payload)


def _status(session_factory, job_id):
    with session_factory() as s:
        return s.get(Job, job_id)


def test_successful_handler(session_factory):
    seen = []
    w = _worker(
        session_factory, {"echo": lambda ctx: seen.append(ctx.payload) or {"n": ctx.payload["n"]}}
    )
    job_id = _enqueue(session_factory, "echo", {"n": 7})
    assert w.run_once() is True
    job = _status(session_factory, job_id)
    assert job.status == "succeeded"
    assert job.result == {"n": 7}
    assert seen == [{"n": 7}]
    assert w.run_once() is False


def test_unknown_job_type_is_dead_with_reason(session_factory):
    job_id = _enqueue(session_factory, "nobody.handles.this")
    _worker(session_factory).run_once()
    job = _status(session_factory, job_id)
    assert job.status == "dead"
    assert "no handler registered" in job.last_error


def test_transient_error_is_retried_later(session_factory):
    def boom(_ctx):
        raise RuntimeError("temporary outage")

    job_id = _enqueue(session_factory, "flaky")
    _worker(session_factory, {"flaky": boom}).run_once()
    job = _status(session_factory, job_id)
    assert job.status == "failed"
    assert job.last_error == "RuntimeError: temporary outage"


def test_permanent_error_and_cooperative_cancel(session_factory):
    def invalid(_ctx):
        raise PermanentJobError("bad payload")

    def cancellable(ctx):
        with ctx.session_factory() as s, s.begin():
            queue.request_cancel(s, ctx.job_id)
        if ctx.is_cancel_requested():
            raise JobCancelled
        return {}

    w = _worker(session_factory, {"invalid": invalid, "long": cancellable})
    a = _enqueue(session_factory, "invalid")
    w.run_once()
    b = _enqueue(session_factory, "long")
    w.run_once()
    assert _status(session_factory, a).status == "dead"
    assert _status(session_factory, b).status == "cancelled"


def test_heartbeat_lifecycle_and_audit(session_factory):
    w = _worker(session_factory, heartbeat_interval=0.2)
    thread = threading.Thread(target=w.run, daemon=True)
    thread.start()
    try:
        time.sleep(0.3)
        with session_factory() as s:
            first = s.get(WorkerHeartbeat, w.worker_id)
            assert first is not None
            assert first.status == "running"
            first_seen = first.last_seen_at
        time.sleep(0.6)
        with session_factory() as s:
            later = s.get(WorkerHeartbeat, w.worker_id)
            assert later.last_seen_at > first_seen, "heartbeat thread must keep updating"
    finally:
        w.stop()
        thread.join(timeout=5)
    assert not thread.is_alive()
    with session_factory() as s:
        assert s.get(WorkerHeartbeat, w.worker_id).status == "stopped"
        actions = s.execute(
            select(AuditLog.action, AuditLog.actor_type, AuditLog.actor_label).order_by(AuditLog.id)
        ).all()
    assert [a for a, _, _ in actions] == ["worker.started", "worker.stopped"]
    assert all(t == "worker" and label == w.worker_id for _, t, label in actions)


def test_heartbeat_uses_database_time(session_factory, migrated_engine):
    w = _worker(session_factory)
    assert w.beat() is True
    with migrated_engine.connect() as conn:
        age = conn.execute(
            text(
                "SELECT extract(epoch FROM now() - last_seen_at) "
                "FROM worker_heartbeats WHERE worker_id = :i"
            ),
            {"i": w.worker_id},
        ).scalar_one()
    assert 0 <= float(age) < 5
