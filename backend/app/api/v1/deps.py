"""Shared API dependencies and serialisation helpers."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth import current_user
from app.config import OperatingMode
from app.timeutils import utc_iso


def db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def require_local_demo(request: Request, user: Annotated[dict, Depends(current_user)]) -> str:
    """Administrator-only, local/research-mode actions (simulated operations). Returns the actor label."""
    if user["role"] != "administrator":
        raise HTTPException(status_code=403, detail="Administrator role required")
    if request.app.state.settings.operating_mode is OperatingMode.LIVE:
        raise HTTPException(status_code=403, detail="Demo actions are disabled in live mode")
    return f"{user['email']} (administrator)"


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
