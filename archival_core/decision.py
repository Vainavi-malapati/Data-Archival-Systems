"""Recommendation decision engine (FR-REC-001..007, FR-MIG-001..003).

Steps: expected cost of every priced class (current class included) -> Policy Shield per
candidate -> anti-thrashing (minimum absolute and relative savings) -> adaptive safety ->
outcome KEEP / TRANSITION / DEFER / BLOCKED with reason codes, an explanation and a
reproducible decision receipt. A transition is never chosen only because a class has a lower
storage price: the comparison uses total expected cost over the horizon, including access,
restore, transition, early-exit and minimum-duration commitments.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from archival_core import COLDNESS
from archival_core.cost import CostBreakdown, expected_cost
from archival_core.policy import (
    ALLOW,
    DEFER,
    DENY,
    ObjectContext,
    PolicyEvaluation,
    PolicyRules,
    evaluate_candidate,
)
from archival_core.pricing import PricingModel

KEEP, TRANSITION, BLOCKED = "KEEP", "TRANSITION", "BLOCKED"
DEFER_OUTCOME = "DEFER"

_VALIDATOR_CODES = {
    "protected": "POLICY_PROTECTED",
    "allowed_classes": "CLASS_NOT_ALLOWED",
    "retrieval_delay": "RETRIEVAL_SLA",
    "min_residency": "MIN_RESIDENCY",
    "cooldown": "MIGRATION_COOLDOWN",
    "history": "INSUFFICIENT_HISTORY",
    "uncertainty": "HIGH_UNCERTAINTY",
    "metadata": "MISSING_METADATA",
}


@dataclass(frozen=True)
class Forecast:
    p7: float
    p30: float
    expected_30: float
    uncertainty: float | None
    model_version: str


@dataclass(frozen=True)
class Decision:
    outcome: str
    current_class: str
    proposed_class: str
    expected_accesses_horizon: float
    cost_current: CostBreakdown
    cost_proposed: CostBreakdown
    savings: Decimal
    savings_pct: float | None
    reason_codes: tuple[str, ...]
    explanation: str
    receipt: dict[str, Any]


def _fmt(d: Decimal) -> str:
    return f"${d:.4f}"


def decide(
    *,
    object_key: str,
    ctx: ObjectContext,
    forecast: Forecast,
    pricing: PricingModel,
    rules: PolicyRules,
    decided_at: str,
    unexpected_archive_access: bool = False,
) -> Decision:
    current = ctx.current_class or "STANDARD"
    horizon = rules.horizon_days
    expected = max(0.0, forecast.expected_30) * horizon / 30.0

    costs: dict[str, CostBreakdown] = {}
    evals: dict[str, PolicyEvaluation] = {}
    for name, cls in pricing.classes.items():
        costs[name] = expected_cost(
            pricing=pricing,
            size_bytes=ctx.size_bytes or 0,
            current_class=current,
            candidate_class=name,
            days_in_current_class=ctx.days_in_current_class or 0,
            horizon_days=horizon,
            expected_accesses=expected,
        )
        evals[name] = evaluate_candidate(
            rules, ctx, name, retrieval_delay_hours=cls.retrieval_delay_hours, uncertainty=forecast.uncertainty
        )

    keep = costs[current].objective

    def savings(c: str) -> Decimal:
        return keep - costs[c].objective

    def worthwhile(c: str) -> bool:
        s = savings(c)
        if c == current or s <= 0 or keep <= 0:
            return False
        return s >= Decimal(str(rules.min_savings_usd)) and float(s / keep * 100) >= rules.min_savings_pct

    ranked = sorted(costs, key=lambda c: costs[c].objective)
    global_best = ranked[0]
    feasible = [c for c in ranked if evals[c].outcome == ALLOW]
    feasible_best = feasible[0] if feasible else current

    codes: list[str] = []
    if unexpected_archive_access and COLDNESS.get(current, 0) > 0:
        codes.append("UNEXPECTED_ARCHIVE_ACCESS")

    if feasible_best != current and worthwhile(feasible_best):
        outcome, proposed = TRANSITION, feasible_best
        codes.append("TRANSITION_REDUCES_EXPECTED_COST")
        if global_best != feasible_best and worthwhile(global_best):
            codes += [
                _VALIDATOR_CODES.get(r.validator, r.validator.upper())
                for r in evals[global_best].results
                if r.outcome != ALLOW
            ]
    elif global_best != current and worthwhile(global_best) and evals[global_best].outcome == DENY:
        outcome, proposed = BLOCKED, global_best
        codes += [
            _VALIDATOR_CODES.get(r.validator, r.validator.upper())
            for r in evals[global_best].results
            if r.outcome == DENY
        ]
    elif global_best != current and worthwhile(global_best) and evals[global_best].outcome == DEFER:
        outcome, proposed = DEFER_OUTCOME, global_best
        codes += [
            _VALIDATOR_CODES.get(r.validator, r.validator.upper())
            for r in evals[global_best].results
            if r.outcome == DEFER
        ]
    else:
        outcome, proposed = KEEP, current
        codes.append("CURRENT_CLASS_LOWEST_EXPECTED_COST" if global_best == current else "SAVINGS_BELOW_THRESHOLD")

    s = savings(proposed)
    pct = float(s / keep * 100) if keep > 0 else None

    # ------------------------------------------------------------------ explanation
    fc = (
        f"Forecast: {forecast.p7:.0%} chance of access within 7 days, {forecast.p30:.0%} within 30 days, "
        f"about {forecast.expected_30:.1f} accesses per 30 days ({expected:.1f} over the {horizon}-day horizon)."
    )
    if outcome == TRANSITION:
        main = (
            f"Move {current} -> {proposed}: expected {horizon}-day cost falls from {_fmt(keep)} to "
            f"{_fmt(costs[proposed].objective)} (saves {_fmt(s)}, {pct:.0f}%), including access, restore, "
            f"transition and minimum-duration charges. All policy checks passed; administrator approval is required."
        )
    elif outcome == BLOCKED:
        main = (
            f"{proposed} would be cheapest ({_fmt(costs[proposed].objective)} vs {_fmt(keep)}), but the Policy Shield "
            f"blocks it: " + " ".join(evals[proposed].reasons) + f" The object stays in {current}."
        )
    elif outcome == DEFER_OUTCOME:
        main = (
            f"{proposed} could save {_fmt(s)}, but the decision is deferred: "
            + " ".join(evals[proposed].reasons)
            + f" The object stays in {current} until the condition clears."
        )
    elif "CURRENT_CLASS_LOWEST_EXPECTED_COST" in codes:
        main = f"Keep {current}: it already has the lowest expected {horizon}-day cost ({_fmt(keep)})."
    else:
        alt = global_best
        main = (
            f"Keep {current}: moving to {alt} would save only {_fmt(savings(alt))}, below the policy minimum of "
            f"${rules.min_savings_usd} and {rules.min_savings_pct:g}% (anti-thrashing threshold)."
        )
    if "UNEXPECTED_ARCHIVE_ACCESS" in codes:
        main += f" Note: the object was accessed while in {current}."

    rejected = []
    for c in ranked:
        if c == proposed:
            continue
        if evals[c].outcome != ALLOW:
            why = " ".join(evals[c].reasons)
        elif c == current:
            why = f"Keeping {current} costs {_fmt(keep)}."
        else:
            diff = costs[c].objective - costs[proposed].objective
            why = f"Expected cost {_fmt(costs[c].objective)} ({'+' if diff >= 0 else ''}{_fmt(diff)} vs the selected option)."
        rejected.append({"storage_class": c, "policy_outcome": evals[c].outcome, "reason": why})

    receipt = {
        "receipt_version": 1,
        "decided_at": decided_at,
        "object": {
            "key": object_key,
            "size_bytes": ctx.size_bytes,
            "current_class": current,
            "days_in_current_class": ctx.days_in_current_class,
            "days_since_last_migration": ctx.days_since_last_migration,
            "history_days": ctx.history_days,
            "protected": ctx.protected,
        },
        "forecast": {
            "p7": forecast.p7,
            "p30": forecast.p30,
            "expected_30": forecast.expected_30,
            "expected_accesses_horizon": expected,
            "uncertainty": forecast.uncertainty,
            "model_version": forecast.model_version,
        },
        "pricing": {"version": pricing.version, "verified": pricing.verified, "label": pricing.label},
        "policy": rules.as_dict(),
        "candidates": [
            {"cost": costs[c].as_dict(), "policy": evals[c].as_dict(), "savings_vs_current": str(savings(c))}
            for c in ranked
        ],
        "selected": {"outcome": outcome, "proposed_class": proposed},
        "rejected_alternatives": rejected,
        "reason_codes": codes,
    }
    return Decision(
        outcome=outcome,
        current_class=current,
        proposed_class=proposed,
        expected_accesses_horizon=expected,
        cost_current=costs[current],
        cost_proposed=costs[proposed],
        savings=s,
        savings_pct=pct,
        reason_codes=tuple(codes),
        explanation=f"{main} {fc}",
        receipt=receipt,
    )
