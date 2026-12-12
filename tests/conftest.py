"""Shared test fixtures.

Integration and E2E tests require TEST_DATABASE_URL pointing at a DISPOSABLE PostgreSQL
database whose name ends with `_test`. Without it they are skipped with a visible reason
(never silently passed).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import Engine, make_url, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.config import Settings, load_settings
from app.db.migrations import alembic_config
from app.db.session import create_db_engine, create_session_factory

# A URL that is syntactically valid but never contacted by unit tests.
UNUSED_DB_URL = "postgresql+psycopg://unit:unit-password@127.0.0.1:1/unit_never_connected"
# Closed port on localhost: connection attempts fail fast with a real driver error.
UNREACHABLE_DB_URL = "postgresql+psycopg://archivaliq:not-a-real-password@127.0.0.1:1/archivaliq_test"

TRUNCATE_ALL = (
    "TRUNCATE jobs, worker_heartbeats, audit_logs, password_reset_tokens, users, datasets, policies, model_versions, experiments, "
    "simulator_state RESTART IDENTITY CASCADE"
)
_SETTINGS_ENV_VARS = [name.upper() for name in Settings.model_fields]


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Remove settings-related environment variables so tests are hermetic."""
    for name in [*_SETTINGS_ENV_VARS, "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"]:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.fixture
def make_settings(clean_env: pytest.MonkeyPatch) -> Callable[..., Settings]:
    def factory(**overrides: object) -> Settings:
        values: dict[str, object] = {"database_url": UNUSED_DB_URL, "app_env": "test"}
        values.update(overrides)
        return load_settings(**values)

    return factory


# --------------------------------------------------------------------------- database
@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; integration/E2E tests need a disposable database")
    database = make_url(url).database or ""
    if not database.endswith("_test"):
        pytest.exit(
            f"Refusing to run against database {database!r}: name must end with '_test'",
            returncode=3,
        )
    return url


@pytest.fixture(scope="session")
def migrated_engine(test_database_url: str) -> Iterator[Engine]:
    """Reset the disposable database to an empty schema, then migrate to head."""
    cfg = alembic_config(test_database_url)
    cfg.attributes["configure_logger"] = False
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_db_engine(test_database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(migrated_engine: Engine) -> sessionmaker[Session]:
    """Session factory over a freshly truncated database (reference data in `roles` is kept)."""
    with migrated_engine.begin() as conn:
        conn.execute(text(TRUNCATE_ALL))
    return create_session_factory(migrated_engine)


ADMIN_EMAIL = "admin@example.test"
VIEWER_EMAIL = "viewer@example.test"
TEST_PASSWORD = "correct-horse-battery"


def create_user(session_factory, email: str, role: str, password: str = TEST_PASSWORD) -> None:
    """Insert a local user with an Argon2id hash (test helper)."""
    from app.auth import hash_password
    from app.db.models import User

    with session_factory() as s, s.begin():
        s.add(
            User(
                email=email,
                display_name=email.split("@")[0],
                role_id=1 if role == "administrator" else 2,
                auth_provider="local",
                password_hash=hash_password(password),
                approved=True,
            )
        )


def login(client, email: str = ADMIN_EMAIL, password: str = TEST_PASSWORD) -> None:
    client.headers["X-Requested-With"] = "ArchivalIQ"
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
