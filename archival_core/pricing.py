"""Versioned pricing model loaded from TOML (ADR-005). All money values are Decimal."""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

DEFAULT_PRICING_FILE = Path(__file__).resolve().parents[1] / "configs" / "pricing" / "demo-ap-south-1-v1.toml"


@dataclass(frozen=True)
class ClassPricing:
    name: str
    display_name: str
    storage_per_gb_month: Decimal
    get_per_1000: Decimal
    retrieval_per_gb: Decimal
    transition_in_per_1000: Decimal
    min_duration_days: int
    min_billable_bytes: int
    overhead_bytes_class_rate: int
    overhead_bytes_standard_rate: int
    requires_restore: bool
    retrieval_delay_hours: float
    retrieval_delay_note: str


@dataclass(frozen=True)
class PricingModel:
    version: str
    region: str
    currency: str
    effective_date: str
    verified: bool
    label: str
    source_urls: tuple[str, ...]
    days_per_month: int
    restore_copy_days: int
    latency_penalty_usd_per_access_hour: Decimal
    classes: dict[str, ClassPricing]
    content_sha256: str

    def cls(self, name: str) -> ClassPricing:
        try:
            return self.classes[name]
        except KeyError as exc:
            raise ValueError(f"storage class {name!r} is not priced in {self.version}") from exc

    def summary(self) -> dict:
        return {
            "version": self.version,
            "region": self.region,
            "currency": self.currency,
            "effective_date": self.effective_date,
            "verified": self.verified,
            "label": self.label,
            "source_urls": list(self.source_urls),
            "content_sha256": self.content_sha256,
            "classes": {
                k: {
                    "display_name": c.display_name,
                    "storage_per_gb_month": str(c.storage_per_gb_month),
                    "get_per_1000": str(c.get_per_1000),
                    "retrieval_per_gb": str(c.retrieval_per_gb),
                    "transition_in_per_1000": str(c.transition_in_per_1000),
                    "min_duration_days": c.min_duration_days,
                    "min_billable_bytes": c.min_billable_bytes,
                    "requires_restore": c.requires_restore,
                    "retrieval_delay_hours": c.retrieval_delay_hours,
                    "retrieval_delay_note": c.retrieval_delay_note,
                }
                for k, c in self.classes.items()
            },
        }


def load_pricing(path: Path = DEFAULT_PRICING_FILE) -> PricingModel:
    raw = path.read_bytes()
    data = tomllib.loads(raw.decode("utf8"))
    classes = {
        name: ClassPricing(
            name=name,
            display_name=c["display_name"],
            storage_per_gb_month=Decimal(c["storage_per_gb_month"]),
            get_per_1000=Decimal(c["get_per_1000"]),
            retrieval_per_gb=Decimal(c["retrieval_per_gb"]),
            transition_in_per_1000=Decimal(c["transition_in_per_1000"]),
            min_duration_days=int(c["min_duration_days"]),
            min_billable_bytes=int(c["min_billable_bytes"]),
            overhead_bytes_class_rate=int(c["overhead_bytes_class_rate"]),
            overhead_bytes_standard_rate=int(c["overhead_bytes_standard_rate"]),
            requires_restore=bool(c["requires_restore"]),
            retrieval_delay_hours=float(c["retrieval_delay_hours"]),
            retrieval_delay_note=str(c["retrieval_delay_note"]),
        )
        for name, c in data["classes"].items()
    }
    return PricingModel(
        version=data["version"],
        region=data["region"],
        currency=data["currency"],
        effective_date=data["effective_date"],
        verified=bool(data["verified"]),
        label=data["label"],
        source_urls=tuple(data.get("source_urls", [])),
        days_per_month=int(data["days_per_month"]),
        restore_copy_days=int(data["restore_copy_days"]),
        latency_penalty_usd_per_access_hour=Decimal(data["latency_penalty_usd_per_access_hour"]),
        classes=classes,
        content_sha256=hashlib.sha256(raw).hexdigest(),
    )
