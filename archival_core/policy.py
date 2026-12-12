"""Policy Shield: deterministic validators that machine learning cannot override (FR-POL-*).

Each validator returns ALLOW, DENY or DEFER with a human-readable message. A candidate move is
permitted only if every validator allows it. Missing or invalid policy data fails closed (DENY).
Keeping the current storage class is always permitted (it is never a policy violation).

These are application-level rules. They are distinct from native S3 Object Lock retention and
legal hold, which this local demonstration does not read (FR-POL-003).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from archival_core import COLDNESS, STORAGE_CLASSES

ALLOW, DENY, DEFER = "ALLOW", "DENY", "DEFER"


@dataclass(frozen=True)
class PolicyRules:
    name: str
    version: int
    allowed_classes: tuple[str, ...] = STORAGE_CLASSES
    protected: bool = False
    max_retrieval_delay_hours: float = 12.0
    min_savings_usd: float = 0.01  # over the evaluation horizon
    min_savings_pct: float = 10.0  # relative to the cost of keeping the current class
    min_residency_days: int = 30  # time in the current class before another move
    cooldown_days: int = 30  # time since the last migration
    require_approval: bool = True
    min_history_days: int = 14  # less history than this -> defer (conservative)
    max_uncertainty: float = 0.25  # forecast dispersion above this -> defer colder moves
    horizon_days: int = 90

    @staticmethod
    def from_dict(name: str, version: int, rules: dict[str, Any]) -> PolicyRules:
        """Validate a stored rule set. Unknown or malformed values raise ValueError (fail closed)."""
        known = {f for f in PolicyRules.__dataclass_fields__ if f not in {"name", "version"}}
        unknown = set(rules) - known
        if unknown:
            raise ValueError(f"unknown policy fields: {sorted(unknown)}")
        values = dict(rules)
        if "allowed_classes" in values:
            classes = tuple(values["allowed_classes"])
            bad = [c for c in classes if c not in STORAGE_CLASSES]
            if bad or not classes:
                raise ValueError(f"invalid allowed_classes: {classes}")
            values["allowed_classes"] = classes
        p = PolicyRules(name=name, version=version, **values)
        for attr in ("max_retrieval_delay_hours", "min_savings_usd", "min_savings_pct", "max_uncertainty"):
            if float(getattr(p, attr)) < 0:
                raise ValueError(f"{attr} must be non-negative")
        for attr in ("min_residency_days", "cooldown_days", "min_history_days"):
            if int(getattr(p, attr)) < 0:
                raise ValueError(f"{attr} must be non-negative")
        if not 1 <= p.horizon_days <= 365:
            raise ValueError("horizon_days must be between 1 and 365")
        return p

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["allowed_classes"] = list(self.allowed_classes)
        return d


@dataclass(frozen=True)
class ObjectContext:
    size_bytes: int | None
    current_class: str | None
    days_in_current_class: float | None
    days_since_last_migration: float | None  # None = never migrated
    history_days: float
    protected: bool = False


@dataclass(frozen=True)
class ValidatorResult:
    validator: str
    outcome: str
    message: str


@dataclass(frozen=True)
class PolicyEvaluation:
    candidate_class: str
    outcome: str
    results: tuple[ValidatorResult, ...] = field(default_factory=tuple)

    @property
    def reasons(self) -> list[str]:
        return [r.message for r in self.results if r.outcome != ALLOW]

    def as_dict(self) -> dict[str, Any]:
        return {
            "candidate_class": self.candidate_class,
            "outcome": self.outcome,
            "results": [asdict(r) for r in self.results],
        }


def evaluate_candidate(
    rules: PolicyRules,
    obj: ObjectContext,
    candidate_class: str,
    *,
    retrieval_delay_hours: float,
    uncertainty: float | None,
) -> PolicyEvaluation:
    """Evaluate one candidate class against every validator."""
    results: list[ValidatorResult] = []

    def add(validator: str, outcome: str, message: str) -> None:
        results.append(ValidatorResult(validator, outcome, message))

    if obj.current_class == candidate_class:
        add("keep_current", ALLOW, "Keeping the current storage class is always permitted.")
        return PolicyEvaluation(candidate_class, ALLOW, tuple(results))

    # Missing metadata: fail closed (defer, never guess).
    if obj.size_bytes is None or obj.current_class is None or obj.days_in_current_class is None:
        add("metadata", DEFER, "Object metadata (size, class or class residency) is missing; decision deferred.")
    else:
        add("metadata", ALLOW, "Object metadata is complete.")

    if obj.protected or rules.protected:
        add(
            "protected", DENY, f"Object is protected by policy '{rules.name}'; storage-class changes are not permitted."
        )
    else:
        add("protected", ALLOW, "Object is not protected.")

    if candidate_class not in rules.allowed_classes:
        add("allowed_classes", DENY, f"{candidate_class} is not an approved storage class under policy '{rules.name}'.")
    else:
        add("allowed_classes", ALLOW, f"{candidate_class} is approved.")

    if retrieval_delay_hours > rules.max_retrieval_delay_hours:
        add(
            "retrieval_delay",
            DENY,
            f"{candidate_class} retrieval can take up to {retrieval_delay_hours:g} h, exceeding the "
            f"{rules.max_retrieval_delay_hours:g} h limit of policy '{rules.name}'.",
        )
    else:
        add("retrieval_delay", ALLOW, f"Retrieval delay {retrieval_delay_hours:g} h is within the limit.")

    if obj.days_in_current_class is not None and obj.days_in_current_class < rules.min_residency_days:
        add(
            "min_residency",
            DEFER,
            f"Object has been in {obj.current_class} for {obj.days_in_current_class:.0f} days; "
            f"policy requires {rules.min_residency_days} days before another change.",
        )
    else:
        add("min_residency", ALLOW, "Minimum residency satisfied.")

    if obj.days_since_last_migration is not None and obj.days_since_last_migration < rules.cooldown_days:
        add(
            "cooldown",
            DEFER,
            f"Last migration was {obj.days_since_last_migration:.0f} days ago; cooldown is {rules.cooldown_days} days.",
        )
    else:
        add("cooldown", ALLOW, "Migration cooldown satisfied.")

    colder = COLDNESS.get(candidate_class, 0) > COLDNESS.get(obj.current_class or "STANDARD", 0)
    if colder and obj.history_days < rules.min_history_days:
        add(
            "history",
            DEFER,
            f"Only {obj.history_days:.0f} days of access history (< {rules.min_history_days}); archival deferred.",
        )
    if colder and uncertainty is None:
        add("uncertainty", DEFER, "No validated forecast uncertainty is available; archival deferred.")
    elif colder and uncertainty > rules.max_uncertainty:
        add(
            "uncertainty",
            DEFER,
            f"Forecast uncertainty {uncertainty:.2f} exceeds the policy limit {rules.max_uncertainty:.2f}.",
        )
    else:
        add("uncertainty", ALLOW, "Forecast uncertainty is acceptable or the move is to a warmer class.")

    outcomes = {r.outcome for r in results}
    overall = DENY if DENY in outcomes else DEFER if DEFER in outcomes else ALLOW
    return PolicyEvaluation(candidate_class, overall, tuple(results))
