"""Historical replay simulator and archival strategies (RES-001..004, FR-TWIN-001).

Every strategy replays the same workload from the same initial state (all objects in STANDARD
at `start_day`) with the same pricing and evaluation horizon. Decisions on day d use only
access counts from days < d (scheduled decisions) or <= d at the end of day d (event-driven
reactions to an archived access), never later days.

Daily accounting uses the same unit prices and rules as `archival_core.cost`:
storage (minimum billable size + archive metadata overhead), requests/retrieval for classes
without restore, one restore per access day for archive classes (restored copy billed for
`restore_copy_days` at the STANDARD rate), transition requests, pro-rated early exit, and
minimum-duration commitments still outstanding at the end of the replay.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, Protocol

import numpy as np

from archival_core import COLDNESS
from archival_core.cost import GB, billable_gb
from archival_core.decision import TRANSITION, Forecast, decide
from archival_core.features import compute_features, history_days
from archival_core.policy import DENY, ObjectContext, PolicyRules, evaluate_candidate
from archival_core.pricing import PricingModel
from archival_core.workload import Workload

REVERSAL_WINDOW_DAYS = 90
COMPONENTS = ("storage", "requests", "retrieval", "restore", "transition", "early_exit", "commitment")


class Strategy(Protocol):
    name: str
    event_driven: bool

    def decide(self, day: int, sim: ReplayState, idx: np.ndarray) -> dict[int, str]: ...


@dataclass
class ReplayState:
    workload: Workload
    pricing: PricingModel
    rules: list[PolicyRules]
    cls: list[str]
    since: np.ndarray
    last_migrated: np.ndarray  # nan = never
    restored_until: np.ndarray
    left_class_at: list[dict[str, int]] = field(default_factory=list)


# --------------------------------------------------------------------------- strategies
class AllStandard:
    name, event_driven = "B1 All Standard", False

    def decide(self, day, sim, idx):
        return {}


class AgeBased:
    """Lifecycle by object age: >= ia_days -> STANDARD_IA, >= glacier_days -> GLACIER."""

    event_driven = False

    def __init__(self, ia_days: int = 30, glacier_days: int = 90) -> None:
        self.ia_days, self.glacier_days = ia_days, glacier_days
        self.name = f"B2 Age-based lifecycle ({ia_days}/{glacier_days} d)"

    def decide(self, day, sim, idx):
        out = {}
        for i in idx:
            age = day - sim.workload.objects[i].created_day
            target = "GLACIER" if age >= self.glacier_days else "STANDARD_IA" if age >= self.ia_days else "STANDARD"
            if COLDNESS[target] > COLDNESS[sim.cls[i]]:  # lifecycle rules only move colder
                out[i] = target
        return out


class InactivityBased:
    """Demote after inactivity; promote back to STANDARD on access (restore + copy)."""

    event_driven = True

    def __init__(self, ia_days: int = 30, glacier_days: int = 90) -> None:
        self.ia_days, self.glacier_days = ia_days, glacier_days
        self.name = f"B3 Inactivity-based ({ia_days}/{glacier_days} d)"

    def decide(self, day, sim, idx):
        c = sim.workload.counts
        out = {}
        for i in idx:
            past = c[i, :day]
            nz = np.flatnonzero(past)
            start = max(0, sim.workload.objects[i].created_day)
            idle = day - (nz[-1] + 1) if nz.size else day - start
            if past.size and past[-1] > 0 and sim.cls[i] != "STANDARD":
                out[i] = "STANDARD"
            elif idle >= self.glacier_days and sim.cls[i] != "GLACIER":
                out[i] = "GLACIER"
            elif idle >= self.ia_days and sim.cls[i] == "STANDARD":
                out[i] = "STANDARD_IA"
        return out


class FrequencyThreshold:
    """Trailing 30-day count: >= hot -> STANDARD, >= 1 -> STANDARD_IA, 0 -> GLACIER."""

    event_driven = False

    def __init__(self, hot: int = 3) -> None:
        self.hot = hot
        self.name = f"B4 Frequency threshold (>= {hot}/30 d hot)"

    def decide(self, day, sim, idx):
        c = sim.workload.counts
        out = {}
        for i in idx:
            n30 = int(c[i, max(0, day - 30) : day].sum())
            target = "STANDARD" if n30 >= self.hot else "STANDARD_IA" if n30 >= 1 else "GLACIER"
            if target != sim.cls[i]:
                out[i] = target
        return out


class ArchivalIQStrategy:
    """Forecast + expected cost + Policy Shield + anti-thrashing (the application's decide())."""

    def __init__(
        self,
        forecaster: Any,
        *,
        name: str = "B5 ArchivalIQ (proposed)",
        event_driven: bool = True,
        rules_override: dict[str, Any] | None = None,
    ) -> None:
        self.forecaster = forecaster
        self.name = name
        self.event_driven = event_driven
        self.rules_override = rules_override or {}

    def decide(self, day, sim, idx):
        w = sim.workload
        if len(idx) == 0:
            return {}
        X = compute_features(w.counts[idx], day, w.created[idx], w.sizes[idx])
        preds = self.forecaster.predict(X)
        hist = history_days(day, w.created)[idx]
        out = {}
        for k, i in enumerate(idx):
            rules = replace(sim.rules[i], **self.rules_override) if self.rules_override else sim.rules[i]
            lm = sim.last_migrated[i]
            ctx = ObjectContext(
                size_bytes=w.objects[i].size_bytes,
                current_class=sim.cls[i],
                days_in_current_class=float(day - sim.since[i]),
                days_since_last_migration=None if np.isnan(lm) else float(day - lm),
                history_days=float(hist[k]),
                # The "no policy" ablation overrides protected=False; otherwise the object flag applies.
                protected=w.objects[i].protected and bool(self.rules_override.get("protected", True)),
            )
            fc = Forecast(
                float(preds["p7"][k]),
                float(preds["p30"][k]),
                float(preds["expected_30"][k]),
                float(preds["uncertainty"][k]),
                getattr(self.forecaster, "version", "unknown"),
            )
            d = decide(
                object_key=w.objects[i].key,
                ctx=ctx,
                forecast=fc,
                pricing=sim.pricing,
                rules=rules,
                decided_at=f"day-{day}",
            )
            if d.outcome == TRANSITION:
                out[i] = d.proposed_class
        return out


# --------------------------------------------------------------------------- simulator
def _dec(x: float) -> Decimal:
    return Decimal(str(x))


def run_replay(
    workload: Workload,
    pricing: PricingModel,
    rules: list[PolicyRules],
    strategy: Strategy,
    *,
    start_day: int = 30,
    decision_interval: int = 7,
) -> dict[str, Any]:
    n, days = workload.counts.shape
    if not 1 <= start_day < days:
        raise ValueError("start_day outside the workload")
    month = Decimal(pricing.days_per_month)
    std = pricing.cls("STANDARD")
    created = workload.created
    sim = ReplayState(
        workload=workload,
        pricing=pricing,
        rules=rules,
        cls=["STANDARD"] * n,
        since=np.minimum(created, start_day).astype(float),
        last_migrated=np.full(n, np.nan),
        restored_until=np.full(n, -1.0),
        left_class_at=[{} for _ in range(n)],
    )
    cost = {k: Decimal(0) for k in COMPONENTS}
    daily_total: list[float] = []
    m = {
        "migrations": 0,
        "reversals": 0,
        "unexpected_archived_accesses": 0,
        "restores": 0,
        "sla_violations": 0,
        "policy_violations": 0,
        "policy_violation_details": {},
    }

    def size_gb(i: int) -> Decimal:
        return Decimal(workload.objects[i].size_bytes) / GB

    def transition(i: int, target: str, day: int) -> None:
        cur = sim.cls[i]
        if target == cur:
            return
        cp, tp = pricing.cls(cur), pricing.cls(target)
        # Policy-violation audit against the object's real policy (DENY validators only).
        ev = evaluate_candidate(
            rules[i],
            ObjectContext(
                workload.objects[i].size_bytes,
                cur,
                float(day - sim.since[i]),
                None,
                999.0,
                workload.objects[i].protected,
            ),
            target,
            retrieval_delay_hours=tp.retrieval_delay_hours,
            uncertainty=0.0,
        )
        denied = [r.validator for r in ev.results if r.outcome == DENY]
        if denied:
            m["policy_violations"] += 1
            for v in denied:
                m["policy_violation_details"][v] = m["policy_violation_details"].get(v, 0) + 1
        cost["transition"] += tp.transition_in_per_1000 / 1000
        if cp.requires_restore:
            cost["transition"] += cp.get_per_1000 / 1000 + size_gb(i) * cp.retrieval_per_gb
        remaining = cp.min_duration_days - (day - sim.since[i])
        if remaining > 0:
            cost["early_exit"] += (
                billable_gb(workload.objects[i].size_bytes, cp.min_billable_bytes)
                * cp.storage_per_gb_month
                * _dec(remaining)
                / month
            )
        left = sim.left_class_at[i]
        if target in left and day - left[target] <= REVERSAL_WINDOW_DAYS:
            m["reversals"] += 1
        left[cur] = day
        sim.cls[i], sim.since[i], sim.last_migrated[i] = target, day, day
        m["migrations"] += 1

    all_idx = np.arange(n)
    for day in range(start_day, days):
        before = sum(cost.values())
        alive = all_idx[created <= day]
        if (day - start_day) % decision_interval == 0:
            for i, target in strategy.decide(day, sim, alive).items():
                transition(i, target, day)
        for i in alive:
            c = pricing.cls(sim.cls[i])
            gbill = billable_gb(workload.objects[i].size_bytes, c.min_billable_bytes)
            cost["storage"] += (
                gbill * c.storage_per_gb_month
                + Decimal(c.overhead_bytes_class_rate) / GB * c.storage_per_gb_month
                + Decimal(c.overhead_bytes_standard_rate) / GB * std.storage_per_gb_month
            ) / month
            a = int(workload.counts[i, day])
            if a == 0:
                continue
            if c.requires_restore:
                m["unexpected_archived_accesses"] += a
                if c.retrieval_delay_hours > rules[i].max_retrieval_delay_hours:
                    m["sla_violations"] += a
                if sim.restored_until[i] < day:
                    m["restores"] += 1
                    cost["restore"] += (
                        c.get_per_1000 / 1000
                        + size_gb(i) * c.retrieval_per_gb
                        + size_gb(i) * std.storage_per_gb_month * pricing.restore_copy_days / month
                    )
                    sim.restored_until[i] = day + pricing.restore_copy_days - 1
            else:
                cost["requests"] += a * c.get_per_1000 / 1000
                cost["retrieval"] += a * size_gb(i) * c.retrieval_per_gb
        if strategy.event_driven and day + 1 < days:
            touched = np.array(
                [i for i in alive if workload.counts[i, day] > 0 and sim.cls[i] != "STANDARD"], dtype=int
            )
            if touched.size:
                for i, target in strategy.decide(day + 1, sim, touched).items():
                    transition(i, target, day + 1)
        daily_total.append(float(sum(cost.values()) - before))

    # Outstanding minimum-duration commitments at the end of the replay (fair to late movers).
    for i in all_idx[created <= days - 1]:
        c = pricing.cls(sim.cls[i])
        remaining = c.min_duration_days - (days - sim.since[i])
        if remaining > 0:
            cost["commitment"] += (
                billable_gb(workload.objects[i].size_bytes, c.min_billable_bytes)
                * c.storage_per_gb_month
                * _dec(remaining)
                / month
            )

    dist: dict[str, int] = {}
    for s in sim.cls:
        dist[s] = dist.get(s, 0) + 1
    total = sum(cost.values())
    return {
        "strategy": strategy.name,
        "costs": {k: float(v) for k, v in cost.items()},
        "total_cost": float(total),
        "metrics": m,
        "final_class_distribution": dist,
        "daily_cost": daily_total,
        "replay_days": days - start_day,
    }
