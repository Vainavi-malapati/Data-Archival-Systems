"""Shared API dependencies and serialisation helpers."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.config import OperatingMode
from app.timeutils import utc_iso

# Authentication is not implemented yet (spec 06). In local/research mode every mutating demo
# action is attributed to this explicit, clearly labelled actor; live mode refuses them.
DEMO_ACTOR = "demo-admin (local mode, authentication not yet implemented)"


def db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def require_local_demo(request: Request) -> str:
    if request.app.state.settings.operating_mode is OperatingMode.LIVE:
        raise HTTPException(status_code=403, detail="Demo actions are disabled in live mode")
    return DEMO_ACTOR


def is_live(request: Request) -> bool:
    return request.app.state.settings.operating_mode is OperatingMode.LIVE


def ser(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return utc_iso(value, timespec="milliseconds")
    return value


def row(obj: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    return {f: ser(getattr(obj, f)) for f in fields}


def page_params(page: int, page_size: int) -> tuple[int, int]:
    if page < 1:
        raise HTTPException(status_code=422, detail="page must be >= 1")
    if not 1 <= page_size <= 200:
        raise HTTPException(status_code=422, detail="page_size must be between 1 and 200")
    return (page - 1) * page_size, page_size
