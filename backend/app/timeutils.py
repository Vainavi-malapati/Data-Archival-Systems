"""UTC timestamp helpers. API timestamps are ISO-8601 with a `Z` suffix (SRS IO-002)."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_iso(value: datetime, timespec: str = "seconds") -> str:
    """Format an aware datetime as UTC ISO-8601 with `Z`. Naive datetimes are rejected."""
    if value.tzinfo is None:
        raise ValueError("naive datetimes are not allowed; store and pass UTC-aware values")
    return value.astimezone(UTC).isoformat(timespec=timespec).replace("+00:00", "Z")


def utc_now_iso() -> str:
    return utc_iso(datetime.now(UTC))
