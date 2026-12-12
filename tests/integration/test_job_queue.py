"""Job queue semantics on PostgreSQL (spec 01 Requirement 4)."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.db.models import Job
from app.jobs import queue

pytestmark = pytest.mark.integration


def _job(session_factory, job_id) -> Job:
    with session_factory() as s:
        return s.get(Job, job_id)


def test_enqueue_claim_complete(session_factory):
    with session_factory() as s, s.begin():
        job_id = queue.enqueue(s, "demo", {"a": 1})
    with session_factory() as s, s.begin():
        claimed = queue.claim_next(s, "worker-a")
    assert claimed is not None
    assert claimed.id == job_id
    assert claimed.payload == {"a": 1}
    assert claimed.attempts == 1
    running = _job(session_factory, job_id)
    assert running.status == "running"
    assert running.locked_by == "worker-a"
    assert running.started_at is not None
    with session_factory() as s, s.begin():
        queue.complete(s, job_id, {"ok": True})
    done = _job(session_factory, job_id)
    assert done.status == "succeeded"
    assert done.result == {"ok": True}
    assert done.locked_by is None
    assert done.finished_at is not None


def test_idempotency_key_returns_existing_job(session_factory):
    with session_factory() as s, s.begin():
        first = queue.enqueue(s, "demo", idempotency_key="op-123")
        second = queue.enqueue(s, "demo", idempotency_key="op-123")
    assert first == second
    with session_factory() as s:
        assert queue.status_counts(s)["queued"] == 1


def test_concurrent_claims_never_return_the_same_job(session_factory):
    with session_factory() as s, s.begin():
        ids = {queue.enqueue(s, "demo"), queue.enqueue(s, "demo")}
    s1, s2 = session_factory(), session_factory()
    try:
        s1.begin()
        s2.begin()
        a = queue.claim_next(s1, "worker-1")  # row lock held until s1 commits
        b = queue.claim_next(s2, "worker-2")  # must skip the locked row
        c = None
        assert a is not None
        assert b is not None
        assert a.id != b.id
        assert {a.id, b.id} == ids
        c = queue.claim_next(s2, "worker-2")
        assert c is None
        s1.commit()
        s2.commit()
    finally:
        s1.close()
        s2.close()


def test_priority_and_delay_respected(session_factory):
    with session_factory() as s, s.begin():
        low = queue.enqueue(s, "demo", priority=200)
        high = queue.enqueue(s, "demo", priority=10)
        queue.enqueue(s, "demo", priority=1, delay_seconds=3600)  # not yet due
    with session_factory() as s, s.begin():
        assert queue.claim_next(s, "w").id == high
    with session_factory() as s, s.begin():
        assert queue.claim_next(s, "w").id == low
    with session_factory() as s, s.begin():
        assert queue.claim_next(s, "w") is None


def test_failure_backoff_then_dead(session_factory, migrated_engine):
    with session_factory() as s, s.begin():
        job_id = queue.enqueue(s, "demo", max_attempts=2)
    with session_factory() as s, s.begin():
        queue.claim_next(s, "w")
        assert queue.fail(s, job_id, "boom") == "failed"
    job = _job(session_factory, job_id)
    assert job.last_error == "boom"
    with migrated_engine.connect() as conn:
        delay = conn.execute(
            text("SELECT extract(epoch FROM run_after - now()) FROM jobs WHERE id = :i"),
            {"i": job_id},
        ).scalar_one()
    assert 3 < float(delay) <= 5.5  # first backoff is 5 s

    with migrated_engine.begin() as conn:  # make it due now
        conn.execute(text("UPDATE jobs SET run_after = now() WHERE id = :i"), {"i": job_id})
    with session_factory() as s, s.begin():
        assert queue.claim_next(s, "w").attempts == 2
        assert queue.fail(s, job_id, "boom again") == "dead"
    assert _job(session_factory, job_id).status == "dead"


def test_permanent_failure_is_dead_immediately(session_factory):
    with session_factory() as s, s.begin():
        job_id = queue.enqueue(s, "demo", max_attempts=5)
    with session_factory() as s, s.begin():
        queue.claim_next(s, "w")
        assert queue.fail(s, job_id, "x" * 5000, permanent=True) == "dead"
    assert len(_job(session_factory, job_id).last_error) == queue.MAX_ERROR_LENGTH


def test_stale_lock_is_reclaimed(session_factory, migrated_engine):
    with session_factory() as s, s.begin():
        job_id = queue.enqueue(s, "demo")
    with session_factory() as s, s.begin():
        queue.claim_next(s, "crashed-worker")
    with migrated_engine.begin() as conn:
        conn.execute(
            text("UPDATE jobs SET locked_at = now() - interval '2 hours' WHERE id = :i"),
            {"i": job_id},
        )
    with session_factory() as s, s.begin():
        assert queue.reclaim_stale(s, lock_timeout_seconds=900) == 1
    job = _job(session_factory, job_id)
    assert job.status == "failed"
    assert "crashed-worker" in job.last_error
    with session_factory() as s, s.begin():
        assert queue.claim_next(s, "w2").id == job_id


def test_cancel_before_claim(session_factory):
    with session_factory() as s, s.begin():
        job_id = queue.enqueue(s, "demo")
        assert queue.request_cancel(s, job_id) is True
    with session_factory() as s, s.begin():
        assert queue.claim_next(s, "w") is None
    assert _job(session_factory, job_id).status == "cancelled"
