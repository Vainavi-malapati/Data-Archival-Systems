"""UTC formatting helper (SRS IO-002)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.timeutils import utc_iso, utc_now_iso

pytestmark = pytest.mark.unit


def test_converts_offsets_to_z():
    ist = timezone(timedelta(hours=5, minutes=30))
    assert utc_iso(datetime(2026, 12, 12, 16, 0, tzinfo=ist)) == "2026-12-12T10:30:00Z"


def test_milliseconds():
    value = datetime(2026, 1, 2, 3, 4, 5, 678901, tzinfo=UTC)
    assert utc_iso(value, timespec="milliseconds") == "2026-01-02T03:04:05.678Z"


def test_naive_rejected():
    with pytest.raises(ValueError, match="naive"):
        utc_iso(datetime(2026, 1, 1))  # noqa: DTZ001 (deliberately naive)


def test_now_is_z():
    assert utc_now_iso().endswith("Z")
