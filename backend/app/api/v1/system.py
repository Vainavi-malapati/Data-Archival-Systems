"""Static runtime facts for the console mode banner (FR-OPS-005). No database access."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from app import APP_NAME, __version__

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/info")
def info(request: Request) -> dict[str, Any]:
    s = request.app.state.settings
    return {
        "name": APP_NAME,
        "version": __version__,
        "environment": s.app_env.value,
        "operating_mode": s.operating_mode.value,
        "allowed_provenance": [p.value for p in s.allowed_provenance],
        "cloud_mutations_enabled": s.cloud_mutations_enabled,
        "auth_provider": s.auth_provider.value,
        "aws_region": s.aws_region,
    }
