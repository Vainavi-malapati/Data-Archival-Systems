"""E2E fixtures: real uvicorn API and worker processes against the disposable test database.

Two API instances are started:
- `healthy`: connected to TEST_DATABASE_URL, with a real worker process producing heartbeats;
- `degraded`: DATABASE_URL points at a closed local port, so readiness genuinely returns 503.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import text

from app.config import Settings
from tests.conftest import TRUNCATE_ALL

ROOT = Path(__file__).resolve().parents[2]
UNREACHABLE_DB_URL = "postgresql+psycopg://archivaliq:not-a-real-password@127.0.0.1:1/archivaliq_test"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _env(database_url: str) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() not in {n.upper() for n in Settings.model_fields} and not k.startswith("AWS_")
    }
    env.update(
        {
            "DATABASE_URL": database_url,
            "APP_ENV": "test",
            "OPERATING_MODE": "local",
            "LOG_LEVEL": "WARNING",
            "DB_CONNECT_TIMEOUT_SECONDS": "2",
            "WORKER_HEARTBEAT_INTERVAL_SECONDS": "1",
            "WORKER_STALE_AFTER_SECONDS": "6",
            "WORKER_POLL_INTERVAL_SECONDS": "0.5",
            "PYTHONPATH": str(ROOT / "backend"),
        }
    )
    return env


def _get(url: str, timeout: float = 3) -> int | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 (local test URL)
            return resp.status
    except urllib.error.HTTPError as err:
        return err.code
    except OSError:
        return None


def _wait(url: str, expect: int, deadline_s: float = 30) -> None:
    end = time.monotonic() + deadline_s
    while time.monotonic() < end:
        if _get(url) == expect:
            return
        time.sleep(0.25)
    raise RuntimeError(f"timed out waiting for {url} to return {expect}")


def _start(args: list[str], env: dict[str, str]) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, *args],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


# Module scope: processes (including the worker) stop before integration tests run.
@pytest.fixture(scope="module")
def servers(test_database_url: str, migrated_engine) -> Iterator[dict[str, str]]:
    with migrated_engine.begin() as conn:
        conn.execute(text(TRUNCATE_ALL))

    healthy_port, degraded_port = _free_port(), _free_port()
    uvicorn = [
        "-m",
        "uvicorn",
        "--factory",
        "app.main:create_app",
        "--host",
        "127.0.0.1",
        "--no-access-log",
    ]
    procs = [
        _start(["-m", "app.worker"], _env(test_database_url)),
        _start([*uvicorn, "--port", str(healthy_port)], _env(test_database_url)),
        _start([*uvicorn, "--port", str(degraded_port)], _env(UNREACHABLE_DB_URL)),
    ]
    urls = {
        "healthy": f"http://127.0.0.1:{healthy_port}",
        "degraded": f"http://127.0.0.1:{degraded_port}",
    }
    try:
        _wait(urls["healthy"] + "/api/v1/health/live", 200)
        _wait(urls["degraded"] + "/api/v1/health/live", 200)
        _wait(urls["healthy"] + "/api/v1/health/ready", 200)  # worker heartbeat recorded
        yield urls
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()


@pytest.fixture
def healthy_url(servers) -> str:
    return servers["healthy"]


@pytest.fixture
def admin_page(page, healthy_url, migrated_engine):
    """A browser page signed in as an administrator through the real login form."""
    from sqlalchemy.orm import sessionmaker

    from tests.conftest import ADMIN_EMAIL, TEST_PASSWORD, create_user

    with migrated_engine.begin() as conn:
        exists = conn.execute(text("SELECT 1 FROM users WHERE email = :e"), {"e": ADMIN_EMAIL}).first()
    if not exists:
        create_user(sessionmaker(bind=migrated_engine), ADMIN_EMAIL, "administrator")
    page.goto(f"{healthy_url}/app/login.html")
    page.fill("#email", ADMIN_EMAIL)
    page.fill("#password", TEST_PASSWORD)
    page.click("#login-submit")
    page.wait_for_url("**/app/overview.html")
    return page


@pytest.fixture
def degraded_url(servers) -> str:
    return servers["degraded"]
