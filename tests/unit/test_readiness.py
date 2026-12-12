"""Pure readiness aggregation and backoff logic (FR-OPS-003, FR-OPS-007)."""

from __future__ import annotations

import pytest

from app.jobs.queue import BACKOFF_CAP_SECONDS, backoff_seconds
from app.services.health import CheckResult, aggregate, check_job_queue, check_worker

pytestmark = pytest.mark.unit


def _c(name: str, status: str, required: bool = True) -> CheckResult:
    return CheckResult(name, status, required)


def test_all_required_ok_is_ready():
    assert aggregate([_c("database", "ok"), _c("worker", "ok")]) == ("ready", 200)


@pytest.mark.parametrize("status", ["unavailable", "pending", "stale", "missing", "unknown"])
def test_any_required_failure_is_not_ready(status):
    assert aggregate([_c("database", "ok"), _c("worker", status)]) == ("not_ready", 503)


def test_optional_failure_does_not_block_readiness():
    assert aggregate([_c("database", "ok"), _c("job_queue", "unknown", required=False)]) == (
        "ready",
        200,
    )


def test_worker_not_required_when_configured():
    assert aggregate([_c("database", "ok"), _c("worker", "stale", required=False)])[1] == 200


def test_dependent_checks_unknown_when_database_down():
    worker = check_worker(None, stale_after_seconds=45, required=True, db_ok=False)
    jobs = check_job_queue(None, db_ok=False)
    assert worker.status == "unknown"
    assert worker.detail == "database unavailable"
    assert jobs.status == "unknown"
    assert jobs.required is False


def test_check_result_serialisation_includes_detail():
    d = CheckResult("database", "ok", True, None, {"latency_ms": 1.5}).as_dict()
    assert d == {"status": "ok", "required": True, "latency_ms": 1.5, "detail": None}


@pytest.mark.parametrize(("attempts", "expected"), [(0, 0.0), (1, 5.0), (2, 10.0), (3, 20.0)])
def test_backoff_doubles(attempts, expected):
    assert backoff_seconds(attempts) == expected


def test_backoff_is_capped():
    assert backoff_seconds(50) == BACKOFF_CAP_SECONDS
