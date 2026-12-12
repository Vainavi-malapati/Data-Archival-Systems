"""Default demonstration business policies (configurable in the Policy Management page)."""

from __future__ import annotations

from typing import Any

DEFAULT_POLICIES: dict[str, dict[str, Any]] = {
    "default": {
        "description": "General data: all classes allowed; retrieval within 12 hours is acceptable.",
        "prefixes": [""],
        "rules": {
            "allowed_classes": ["STANDARD", "STANDARD_IA", "GLACIER"],
            "max_retrieval_delay_hours": 12.0,
            "min_savings_usd": 0.01,
            "min_savings_pct": 10.0,
            "min_residency_days": 30,
            "cooldown_days": 30,
            "require_approval": True,
            "min_history_days": 14,
            "max_uncertainty": 0.25,
            "horizon_days": 90,
        },
    },
    "finance-records": {
        "description": "Finance invoices and reports: must be retrievable within 1 hour (no archive tier).",
        "prefixes": ["finance/", "reports/finance/"],
        "rules": {
            "allowed_classes": ["STANDARD", "STANDARD_IA", "GLACIER"],
            "max_retrieval_delay_hours": 1.0,
            "min_savings_usd": 0.01,
            "min_savings_pct": 10.0,
            "min_residency_days": 30,
            "cooldown_days": 30,
            "require_approval": True,
            "min_history_days": 14,
            "max_uncertainty": 0.25,
            "horizon_days": 90,
        },
    },
    "compliance-protected": {
        "description": "Compliance and legal-hold records: protected, never moved automatically.",
        "prefixes": ["compliance/"],
        "rules": {
            "allowed_classes": ["STANDARD"],
            "protected": True,
            "max_retrieval_delay_hours": 0.0,
            "min_savings_usd": 0.01,
            "min_savings_pct": 10.0,
            "min_residency_days": 30,
            "cooldown_days": 30,
            "require_approval": True,
            "min_history_days": 14,
            "max_uncertainty": 0.25,
            "horizon_days": 90,
        },
    },
}


def match_policy(key: str, policies: dict[str, list[str]]) -> str:
    """Longest matching prefix wins; falls back to 'default'."""
    best, best_len = "default", -1
    for name, prefixes in policies.items():
        for p in prefixes:
            if key.startswith(p) and len(p) > best_len:
                best, best_len = name, len(p)
    return best
