"""Configuration safety rules (SEC-CFG-001..003, FR-OPS-006)."""

from __future__ import annotations

import pytest

from app.config import ConfigurationError, OperatingMode, Provenance

pytestmark = pytest.mark.unit

COGNITO = {
    "auth_provider": "cognito",
    "cognito_user_pool_id": "ap-south-1_example",
    "cognito_app_client_id": "exampleclientid",
    "cognito_domain": "auth.example.invalid",
}


def test_defaults_are_safe(make_settings):
    s = make_settings()
    assert s.operating_mode is OperatingMode.LOCAL
    assert s.cloud_mutations_enabled is False
    assert s.allow_dev_accounts is False
    assert s.aws_region == "ap-south-1"
    assert s.allowed_provenance == (Provenance.SAMPLE, Provenance.SYNTHETIC)


def test_database_url_is_not_exposed_in_repr(make_settings):
    s = make_settings(database_url="postgresql+psycopg://u:SuperSecret123@db/x")
    assert "SuperSecret123" not in repr(s)
    assert "SuperSecret123" not in str(s.model_dump())


def test_live_mode_requires_cognito_and_bucket_allowlist(make_settings):
    with pytest.raises(ConfigurationError) as exc:
        make_settings(operating_mode="live")
    msg = str(exc.value)
    assert "AUTH_PROVIDER=cognito" in msg
    assert "COGNITO_USER_POOL_ID" in msg
    assert "AWS_ALLOWED_BUCKETS" in msg


def test_live_mode_accepted_when_complete(make_settings):
    s = make_settings(operating_mode="live", aws_allowed_buckets="test-bucket-a, b2", **COGNITO)
    assert s.allowed_buckets == ["test-bucket-a", "b2"]
    assert set(s.allowed_provenance) == set(Provenance)


@pytest.mark.parametrize("mode", ["local", "research"])
def test_cloud_mutations_rejected_outside_live(make_settings, mode):
    with pytest.raises(ConfigurationError, match="CLOUD_MUTATIONS_ENABLED"):
        make_settings(operating_mode=mode, cloud_mutations_enabled=True)


def test_cloud_mutations_allowed_in_complete_live_config(make_settings):
    s = make_settings(
        operating_mode="live", aws_allowed_buckets="b", cloud_mutations_enabled=True, **COGNITO
    )
    assert s.cloud_mutations_enabled is True


@pytest.mark.parametrize("env", ["staging", "production"])
def test_deployed_env_rejects_local_conveniences(make_settings, env):
    with pytest.raises(ConfigurationError) as exc:
        make_settings(app_env=env, allow_dev_accounts=True)
    msg = str(exc.value)
    assert "ALLOW_DEV_ACCOUNTS" in msg
    assert "AUTH_PROVIDER must be cognito" in msg
    assert "ENFORCE_HTTPS" in msg


@pytest.mark.parametrize("env", ["staging", "production"])
def test_deployed_env_rejects_static_aws_keys(make_settings, clean_env, env):
    clean_env.setenv("AWS_ACCESS_KEY_ID", "AKIAEXAMPLENOTREAL")
    with pytest.raises(ConfigurationError, match="static AWS credentials"):
        make_settings(app_env=env, enforce_https=True, **COGNITO)


def test_deployed_env_accepted_when_hardened(make_settings):
    s = make_settings(app_env="production", enforce_https=True, **COGNITO)
    assert s.is_dev_like is False


def test_stale_threshold_must_exceed_heartbeat_interval(make_settings):
    with pytest.raises(ConfigurationError, match="WORKER_STALE_AFTER_SECONDS"):
        make_settings(worker_heartbeat_interval_seconds=30, worker_stale_after_seconds=10)


def test_invalid_values_report_field_without_echoing_input(make_settings):
    with pytest.raises(ConfigurationError) as exc:
        make_settings(aws_region="not a region", log_level="loud")
    msg = str(exc.value)
    assert "AWS_REGION" in msg
    assert "LOG_LEVEL" in msg
    assert "not a region" not in msg


def test_missing_database_url_is_reported(clean_env):
    from app.config import load_settings

    with pytest.raises(ConfigurationError, match="DATABASE_URL"):
        load_settings()


def test_environment_variables_are_read(clean_env):
    from app.config import load_settings

    clean_env.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    clean_env.setenv("OPERATING_MODE", "research")
    s = load_settings()
    assert s.operating_mode is OperatingMode.RESEARCH
    assert Provenance.HISTORICAL in s.allowed_provenance
