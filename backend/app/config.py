"""Runtime configuration and startup safety validation.

Settings are read from process environment variables only (docker compose injects `.env`).
Unsafe combinations are rejected at construction time (SRS SEC-CFG-001..003, FR-OPS-006),
so the API and worker refuse to start rather than run with dangerous defaults.
"""

from __future__ import annotations

import os
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]


class AppEnv(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class OperatingMode(StrEnum):
    LOCAL = "local"
    RESEARCH = "research"
    LIVE = "live"


class AuthProviderName(StrEnum):
    LOCAL = "local"
    COGNITO = "cognito"


class Provenance(StrEnum):
    SAMPLE = "SAMPLE"
    SYNTHETIC = "SYNTHETIC"
    HISTORICAL = "HISTORICAL"
    LIVE_AWS = "LIVE_AWS"


ALLOWED_PROVENANCE: dict[OperatingMode, tuple[Provenance, ...]] = {
    OperatingMode.LOCAL: (Provenance.SAMPLE, Provenance.SYNTHETIC),
    OperatingMode.RESEARCH: (Provenance.SAMPLE, Provenance.SYNTHETIC, Provenance.HISTORICAL),
    OperatingMode.LIVE: tuple(Provenance),
}

_STATIC_AWS_KEY_VARS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
_DEPLOYED_ENVS = (AppEnv.STAGING, AppEnv.PRODUCTION)


class ConfigurationError(ValueError):
    """Raised when settings form an unsafe or incomplete combination."""


class Settings(BaseSettings):
    """Validated application settings. Field names map to upper-case environment variables."""

    # hide_input_in_errors: validation errors must never echo values such as DATABASE_URL.
    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False, hide_input_in_errors=True)

    app_env: AppEnv = AppEnv.LOCAL
    operating_mode: OperatingMode = OperatingMode.LOCAL
    log_level: str = "INFO"

    database_url: SecretStr
    db_connect_timeout_seconds: int = Field(default=3, ge=1, le=30)

    worker_heartbeat_interval_seconds: float = Field(default=10.0, gt=0, le=300)
    worker_stale_after_seconds: float = Field(default=45.0, gt=0, le=3600)
    worker_poll_interval_seconds: float = Field(default=2.0, gt=0, le=60)
    worker_required_for_readiness: bool = True
    job_lock_timeout_seconds: int = Field(default=900, ge=10)

    auth_provider: AuthProviderName = AuthProviderName.LOCAL
    # HMAC key for session cookies. If empty, a random per-process key is used (sessions end on restart).
    session_secret: SecretStr = SecretStr("")
    # Optional zero-cost email for password resets (any existing SMTP account, e.g. a Gmail app password).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    public_base_url: str = ""  # e.g. https://xyz.trycloudflare.com; required for emailed reset links
    guest_demo_enabled: bool = True
    allow_dev_accounts: bool = False
    cognito_user_pool_id: str = ""
    cognito_app_client_id: str = ""
    cognito_domain: str = ""

    aws_region: str = Field(default="ap-south-1", pattern=r"^[a-z]{2}(-[a-z]+)+-\d$")
    aws_allowed_buckets: str = ""
    cloud_mutations_enabled: bool = False

    enforce_https: bool = False
    cors_allowed_origins: str = ""
    frontend_dir: Path = _REPO_ROOT / "frontend"

    @field_validator("log_level")
    @classmethod
    def _valid_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"unsupported LOG_LEVEL {value!r}")
        return level

    @model_validator(mode="after")
    def _safety_rules(self) -> Settings:
        errors: list[str] = []

        # SEC-CFG-001: live mode requires Cognito and an explicit bucket allowlist.
        if self.operating_mode is OperatingMode.LIVE:
            if self.auth_provider is not AuthProviderName.COGNITO:
                errors.append("OPERATING_MODE=live requires AUTH_PROVIDER=cognito")
            missing = [
                name
                for name, value in (
                    ("COGNITO_USER_POOL_ID", self.cognito_user_pool_id),
                    ("COGNITO_APP_CLIENT_ID", self.cognito_app_client_id),
                    ("COGNITO_DOMAIN", self.cognito_domain),
                )
                if not value.strip()
            ]
            if missing:
                errors.append(f"OPERATING_MODE=live requires {', '.join(missing)}")
            if not self.allowed_buckets:
                errors.append("OPERATING_MODE=live requires a non-empty AWS_ALLOWED_BUCKETS")

        # SEC-CFG-002: cloud mutations only in live mode.
        if self.cloud_mutations_enabled and self.operating_mode is not OperatingMode.LIVE:
            errors.append("CLOUD_MUTATIONS_ENABLED=true is only permitted when OPERATING_MODE=live")

        # SEC-CFG-003: deployed environments must not use local/dev conveniences.
        if self.app_env in _DEPLOYED_ENVS:
            env = self.app_env.value
            if self.allow_dev_accounts:
                errors.append(f"ALLOW_DEV_ACCOUNTS must be false when APP_ENV={env}")
            if self.auth_provider is not AuthProviderName.COGNITO:
                errors.append(f"AUTH_PROVIDER must be cognito when APP_ENV={env}")
            if not self.enforce_https:
                errors.append(f"ENFORCE_HTTPS must be true when APP_ENV={env}")
            present = [name for name in _STATIC_AWS_KEY_VARS if os.environ.get(name)]
            if present:
                errors.append(
                    f"static AWS credentials ({', '.join(present)}) are not allowed when APP_ENV={env}; use an IAM role"
                )

        if self.worker_stale_after_seconds <= self.worker_heartbeat_interval_seconds:
            errors.append("WORKER_STALE_AFTER_SECONDS must be greater than WORKER_HEARTBEAT_INTERVAL_SECONDS")

        if errors:
            raise ConfigurationError("Unsafe or incomplete configuration: " + "; ".join(errors))
        return self

    @property
    def allowed_buckets(self) -> list[str]:
        return [b.strip() for b in self.aws_allowed_buckets.split(",") if b.strip()]

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def allowed_provenance(self) -> tuple[Provenance, ...]:
        return ALLOWED_PROVENANCE[self.operating_mode]

    @property
    def is_dev_like(self) -> bool:
        return self.app_env in (AppEnv.LOCAL, AppEnv.TEST)


def load_settings(**overrides: object) -> Settings:
    """Build settings, converting validation failures into a secret-free ConfigurationError."""
    try:
        return Settings(**overrides)  # type: ignore[arg-type]
    except ValidationError as exc:
        problems = []
        for err in exc.errors(include_url=False, include_input=False, include_context=False):
            location = ".".join(str(part) for part in err["loc"]).upper() or "settings"
            problems.append(f"{location}: {err['msg']}")
        raise ConfigurationError("Invalid configuration: " + "; ".join(problems)) from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return process-wide settings from the environment (validated once)."""
    return load_settings()
