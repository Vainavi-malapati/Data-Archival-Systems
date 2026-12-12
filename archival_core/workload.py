"""Seeded synthetic workload generator (FR-DATA-005). Output is SYNTHETIC by definition.

Object names imitate common enterprise object types (logs, backups, invoices, reports, images,
documents, compliance records). They are invented examples, not real company records; every
generated identifier contains "SYN" or lives under a synthetic path.

Days are indexed 0..days-1 (day days-1 is the most recent complete day). Access counts per
day are Poisson draws from a behaviour profile's daily rate.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

PROFILES = ("frequent", "moderate", "rare", "cooling", "periodic", "bursty", "reactivated", "dormant")


@dataclass(frozen=True)
class WorkloadConfig:
    seed: int = 20261212
    num_objects: int = 300
    days: int = 180
    include_demo_objects: bool = True

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ObjectSpec:
    key: str
    category: str
    profile: str
    size_bytes: int
    created_day: int
    storage_class: str
    class_since_day: int
    policy_key: str
    protected: bool = False
    last_migrated_day: int | None = None
    demo_role: str | None = None


@dataclass
class Workload:
    config: WorkloadConfig
    objects: list[ObjectSpec]
    counts: np.ndarray  # (n_objects, days) integer daily access counts
    notes: list[str] = field(default_factory=list)

    @property
    def created(self) -> np.ndarray:
        return np.array([o.created_day for o in self.objects])

    @property
    def sizes(self) -> np.ndarray:
        return np.array([o.size_bytes for o in self.objects], dtype=float)

    def manifest(self) -> dict[str, Any]:
        profiles: dict[str, int] = {}
        for o in self.objects:
            profiles[o.profile] = profiles.get(o.profile, 0) + 1
        return {
            "source_type": "SYNTHETIC",
            "generator": "archival_core.workload v1",
            "random_seed": self.config.seed,
            "object_count": len(self.objects),
            "observation_period_days": self.config.days,
            "event_count": int(self.counts.sum()),
            "generation_parameters": self.config.as_dict(),
            "profiles": profiles,
            "known_limitations": [
                "Synthetic workload: not real enterprise or AWS telemetry.",
                "Daily resolution: event timestamps are spread uniformly within each day.",
                "Accesses are whole-object GETs; partial reads and writes are not modelled.",
                "Behaviour profiles are hand-designed; real workloads may differ substantially.",
            ],
        }


# category -> (share, median size bytes, sigma, profile weights, policy)
_CATEGORIES: dict[str, tuple[float, float, float, dict[str, float], str]] = {
    "logs": (0.30, 1.5e9, 0.8, {"cooling": 0.35, "dormant": 0.45, "rare": 0.15, "bursty": 0.05}, "default"),
    "backups": (0.10, 80e9, 0.9, {"dormant": 0.6, "rare": 0.35, "moderate": 0.05}, "default"),
    "invoices": (0.17, 400e3, 1.0, {"rare": 0.5, "moderate": 0.3, "periodic": 0.2}, "finance-records"),
    "reports": (0.10, 30e6, 0.9, {"periodic": 0.7, "moderate": 0.2, "rare": 0.1}, "finance-records"),
    "images": (0.15, 3e6, 0.9, {"frequent": 0.5, "moderate": 0.35, "reactivated": 0.15}, "default"),
    "documents": (0.13, 8e6, 1.0, {"moderate": 0.35, "rare": 0.4, "bursty": 0.15, "reactivated": 0.1}, "default"),
    "compliance": (0.05, 2e6, 0.7, {"rare": 0.6, "dormant": 0.4}, "compliance-protected"),
}


def _key(category: str, i: int, rng: np.random.Generator) -> str:
    month = int(rng.integers(1, 13))
    day = int(rng.integers(1, 29))
    return {
        "logs": f"logs/app-server-{i % 7:02d}/2026-{month:02d}-{day:02d}/app-SYN-{i:04d}.log.gz",
        "backups": f"backups/db/nightly-SYN-{i:04d}-2026-{month:02d}-{day:02d}.tar.gz",
        "invoices": f"finance/invoices/2026/INV-SYN-{i:05d}.pdf",
        "reports": f"reports/finance/monthly-SYN-{i:04d}-2026-{month:02d}.xlsx",
        "images": f"media/images/product-SYN-{i:04d}.webp",
        "documents": f"documents/shared/doc-SYN-{i:04d}.docx",
        "compliance": f"compliance/records/record-SYN-{i:04d}.pdf",
    }[category]


def _rates(profile: str, days: int, rng: np.random.Generator) -> np.ndarray:
    d = np.arange(days, dtype=float)
    if profile == "frequent":
        return np.full(days, rng.uniform(2.0, 6.0))
    if profile == "moderate":
        return np.full(days, rng.uniform(0.15, 0.8))
    if profile == "rare":
        return np.full(days, rng.uniform(0.004, 0.03))
    if profile == "dormant":
        return np.full(days, rng.uniform(0.0, 0.002))
    if profile == "cooling":
        start = rng.uniform(1.5, 4.0)
        tau = rng.uniform(12.0, 35.0)
        origin = rng.integers(0, max(1, days // 2))
        r = start * np.exp(-(d - origin) / tau)
        r[d < origin] = start
        return r
    if profile == "periodic":
        r = np.full(days, 0.01)
        period = 30
        offset = int(rng.integers(0, period))
        for s in range(offset, days, period):
            r[s : s + 2] = rng.uniform(2.0, 5.0)
        return r
    if profile == "bursty":
        r = np.full(days, rng.uniform(0.01, 0.05))
        for _ in range(int(rng.integers(2, 5))):
            s = int(rng.integers(0, days))
            r[s : s + int(rng.integers(1, 4))] = rng.uniform(8.0, 25.0)
        return r
    if profile == "reactivated":
        r = np.zeros(days)
        r[days - int(rng.integers(10, 25)) :] = rng.uniform(1.0, 3.0)
        return r
    raise ValueError(profile)


def _demo_objects(days: int, rng: np.random.Generator) -> list[tuple[ObjectSpec, np.ndarray]]:
    """Fixed, named objects used by the demonstration scenario (still synthetic)."""
    zeros = np.zeros(days)
    specs = []
    # 1. Dormant historical log in STANDARD -> archival recommended; later receives a live burst.
    specs.append(
        (
            ObjectSpec(
                "logs/archive/payment-gateway-SYN-2026-05.log.gz",
                "logs",
                "dormant",
                int(3.2e9),
                -200,
                "STANDARD",
                -200,
                "default",
                demo_role="burst_candidate",
            ),
            zeros.copy(),
        )
    )
    # 2. Protected legal record: cheapest class is archival, but the policy blocks it.
    specs.append(
        (
            ObjectSpec(
                "compliance/legal-hold/contract-SYN-0001.pdf",
                "compliance",
                "dormant",
                int(45e9),
                -250,
                "STANDARD",
                -250,
                "compliance-protected",
                protected=True,
                demo_role="protected_record",
            ),
            zeros.copy(),
        )
    )
    # 3. Periodic finance report under a 1-hour retrieval SLA: Glacier blocked, IA allowed.
    r = np.full(days, 0.0)
    for s in range(5, days, 30):
        r[s : s + 1] = 1.0
    specs.append(
        (
            ObjectSpec(
                "reports/finance/quarterly-board-pack-SYN-2026-Q2.pdf",
                "reports",
                "periodic",
                int(12e9),
                -150,
                "STANDARD",
                -150,
                "finance-records",
                demo_role="sla_limited_report",
            ),
            r,
        )
    )
    # 4. Recently migrated backup (10 days in STANDARD_IA): cooldown / residency defer.
    specs.append(
        (
            ObjectSpec(
                "backups/db/nightly-SYN-2026-10-28.tar.gz",
                "backups",
                "dormant",
                int(120e9),
                -60,
                "STANDARD_IA",
                days - 10,
                "default",
                last_migrated_day=days - 10,
                demo_role="recently_migrated",
            ),
            zeros.copy(),
        )
    )
    # 5. Hot web asset: stays in STANDARD.
    specs.append(
        (
            ObjectSpec(
                "media/images/homepage-hero-SYN.webp",
                "images",
                "frequent",
                int(2.4e6),
                -300,
                "STANDARD",
                -300,
                "default",
                demo_role="hot_object",
            ),
            np.full(days, 6.0),
        )
    )
    # 6. Archived log that became active again: unexpected archived accesses -> move back.
    r = np.zeros(days)
    r[days - 12 :] = 2.0
    specs.append(
        (
            ObjectSpec(
                "logs/app-server-legacy/2026-02-11/app-SYN-legacy.log.gz",
                "logs",
                "reactivated",
                int(900e6),
                -310,
                "GLACIER",
                -200,
                "default",
                last_migrated_day=-200,
                demo_role="reactivated_archive",
            ),
            r,
        )
    )
    return specs


def generate_workload(config: WorkloadConfig = WorkloadConfig()) -> Workload:
    if config.num_objects < 10 or config.days < 30:
        raise ValueError("num_objects must be >= 10 and days >= 30")
    rng = np.random.default_rng(config.seed)
    days = config.days
    objects: list[ObjectSpec] = []
    rate_rows: list[np.ndarray] = []

    if config.include_demo_objects:
        for spec, rates in _demo_objects(days, rng):
            objects.append(spec)
            rate_rows.append(rates)

    names = list(_CATEGORIES)
    shares = np.array([_CATEGORIES[c][0] for c in names])
    remaining = config.num_objects - len(objects)
    cats = rng.choice(len(names), size=remaining, p=shares / shares.sum())
    for i, ci in enumerate(cats):
        category = names[ci]
        _, median, sigma, weights, policy = _CATEGORIES[category]
        profile = rng.choice(list(weights), p=np.array(list(weights.values())) / sum(weights.values()))
        size = int(max(1024, rng.lognormal(np.log(median), sigma)))
        created = int(rng.integers(-400, 0))
        if rng.random() < 0.12:  # newly created objects within the window
            created = int(rng.integers(days - 40, days - 5))
        storage_class, since, migrated = "STANDARD", created, None
        if profile in ("dormant", "rare") and category in ("logs", "backups") and created < -60:
            roll = rng.random()
            if roll < 0.15:
                storage_class, since = "GLACIER", int(rng.integers(created + 30, 0))
                migrated = since
            elif roll < 0.30:
                storage_class, since = "STANDARD_IA", int(rng.integers(created + 30, 0))
                migrated = since
        objects.append(
            ObjectSpec(
                _key(category, i, rng),
                category,
                str(profile),
                size,
                created,
                storage_class,
                since,
                policy,
                protected=category == "compliance",
                last_migrated_day=migrated,
            )
        )
        rate_rows.append(_rates(str(profile), days, rng))

    rates = np.vstack(rate_rows)
    counts = rng.poisson(np.clip(rates, 0, None)).astype(np.int32)
    for idx, o in enumerate(objects):  # no accesses before an object exists
        if o.created_day > 0:
            counts[idx, : o.created_day] = 0
    return Workload(config=config, objects=objects, counts=counts)


def event_times_for_day(count: int, rng: np.random.Generator) -> np.ndarray:
    """Seconds offsets (0..86399) for `count` events within one day, sorted."""
    return np.sort(rng.integers(0, 86400, size=count))
