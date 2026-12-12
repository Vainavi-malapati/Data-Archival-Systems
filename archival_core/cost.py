"""Expected total cost of keeping an object in, or moving it to, a storage class (FR-COST-003..006).

Units: sizes in bytes, 1 GB = 2**30 bytes (S3 bills GB as binary gigabytes), money in Decimal USD.

For a candidate class c over a horizon of H days with E expected accesses:

    storage        = billable_GB(c) * price_c * H / 30            (+ archive metadata overhead)
    requests       = E * get_c / 1000                             (classes without restore)
    retrieval      = E * GB * retrieval_c                         (classes without restore)
    restore        = R * (restore_request + GB * retrieval_c + GB * STANDARD_price * copy_days / 30)
                     with R = min(E, H / copy_days)  (accesses within one restored-copy window share a restore)
    transition     = transition request of c (+ one restore when leaving an archive class)
    early_exit     = remaining minimum duration of the current class, pro-rated (when moving)
    commitment     = minimum duration of c beyond the horizon (when moving), FR-COST-005
    latency        = lambda * E * retrieval_delay_hours(c)        (configurable penalty, not money)

`monetary_total` excludes the latency penalty; `objective` includes it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal

from archival_core.pricing import PricingModel

GB = Decimal(2**30)
_Q = Decimal("0.000001")


def _d(value: float | int | Decimal) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _money(value: Decimal) -> Decimal:
    return value.quantize(_Q, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class CostBreakdown:
    storage_class: str
    horizon_days: int
    expected_accesses: Decimal
    storage: Decimal
    metadata_overhead: Decimal
    requests: Decimal
    retrieval: Decimal
    restore: Decimal
    transition: Decimal
    early_exit: Decimal
    commitment_beyond_horizon: Decimal
    latency_penalty: Decimal
    monetary_total: Decimal
    objective: Decimal
    retrieval_delay_hours: float
    notes: tuple[str, ...]

    def as_dict(self) -> dict:
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, Decimal):
                d[k] = str(v)
        d["notes"] = list(self.notes)
        return d


def billable_gb(size_bytes: int, min_billable_bytes: int) -> Decimal:
    return Decimal(max(size_bytes, min_billable_bytes)) / GB


def expected_cost(
    *,
    pricing: PricingModel,
    size_bytes: int,
    current_class: str,
    candidate_class: str,
    days_in_current_class: float,
    horizon_days: int,
    expected_accesses: float,
    latency_penalty_per_access_hour: Decimal | None = None,
) -> CostBreakdown:
    if size_bytes < 0:
        raise ValueError("size_bytes must be non-negative")
    if horizon_days <= 0:
        raise ValueError("horizon_days must be positive")
    if expected_accesses < 0:
        raise ValueError("expected_accesses must be non-negative")

    cur = pricing.cls(current_class)
    cand = pricing.cls(candidate_class)
    std = pricing.cls("STANDARD")
    month = Decimal(pricing.days_per_month)
    horizon = Decimal(horizon_days)
    accesses = _d(round(expected_accesses, 6))
    size_gb = Decimal(size_bytes) / GB
    moving = candidate_class != current_class
    notes: list[str] = []

    # Storage (with minimum billable size) and archive metadata overhead.
    cand_gb = billable_gb(size_bytes, cand.min_billable_bytes)
    if cand.min_billable_bytes and size_bytes < cand.min_billable_bytes:
        notes.append(f"billed at the {cand.min_billable_bytes // 1024} KB minimum object size")
    storage = cand_gb * cand.storage_per_gb_month * horizon / month
    overhead_monthly = (
        Decimal(cand.overhead_bytes_class_rate) / GB * cand.storage_per_gb_month
        + Decimal(cand.overhead_bytes_standard_rate) / GB * std.storage_per_gb_month
    )
    overhead = overhead_monthly * horizon / month

    # Access charges.
    requests = retrieval = restore = Decimal(0)
    if cand.requires_restore:
        copy_days = Decimal(pricing.restore_copy_days)
        restores = min(accesses, horizon / copy_days) if accesses > 0 else Decimal(0)
        per_restore = (
            cand.get_per_1000 / 1000
            + size_gb * cand.retrieval_per_gb
            + size_gb * std.storage_per_gb_month * copy_days / month
        )
        restore = restores * per_restore
        if accesses > 0:
            notes.append(f"each access requires a restore ({cand.retrieval_delay_note})")
    else:
        requests = accesses * cand.get_per_1000 / 1000
        retrieval = accesses * size_gb * cand.retrieval_per_gb

    # Moving costs.
    transition = early_exit = commitment = Decimal(0)
    if moving:
        transition = cand.transition_in_per_1000 / 1000
        if cur.requires_restore:
            transition += cur.get_per_1000 / 1000 + size_gb * cur.retrieval_per_gb
            notes.append("leaving an archive class requires a restore before the copy")
        remaining_cur = Decimal(cur.min_duration_days) - _d(days_in_current_class)
        if remaining_cur > 0:
            cur_gb = billable_gb(size_bytes, cur.min_billable_bytes)
            early_exit = cur_gb * cur.storage_per_gb_month * remaining_cur / month
            notes.append(f"early exit: {remaining_cur:.0f} days of {current_class} minimum duration remain")
        beyond = Decimal(cand.min_duration_days) - horizon
        if beyond > 0:
            commitment = (cand_gb * cand.storage_per_gb_month + overhead_monthly) * beyond / month
            notes.append(f"{cand.min_duration_days}-day minimum duration extends {beyond:.0f} days past the horizon")

    penalty_rate = (
        pricing.latency_penalty_usd_per_access_hour
        if latency_penalty_per_access_hour is None
        else latency_penalty_per_access_hour
    )
    latency = penalty_rate * accesses * _d(cand.retrieval_delay_hours)

    monetary = storage + overhead + requests + retrieval + restore + transition + early_exit + commitment
    return CostBreakdown(
        storage_class=candidate_class,
        horizon_days=horizon_days,
        expected_accesses=accesses,
        storage=_money(storage),
        metadata_overhead=_money(overhead),
        requests=_money(requests),
        retrieval=_money(retrieval),
        restore=_money(restore),
        transition=_money(transition),
        early_exit=_money(early_exit),
        commitment_beyond_horizon=_money(commitment),
        latency_penalty=_money(latency),
        monetary_total=_money(monetary),
        objective=_money(monetary + latency),
        retrieval_delay_hours=cand.retrieval_delay_hours,
        notes=tuple(notes),
    )


def compare_classes(
    *, pricing: PricingModel, candidates: tuple[str, ...] | None = None, **kwargs
) -> list[CostBreakdown]:
    names = candidates or tuple(pricing.classes)
    return [expected_cost(pricing=pricing, candidate_class=c, **kwargs) for c in names]
