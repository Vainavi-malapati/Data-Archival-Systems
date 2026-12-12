"""Cost formulas (independently hand-calculated expectations), Policy Shield and decision engine."""

from __future__ import annotations

from decimal import Decimal

import pytest

from archival_core.cost import expected_cost
from archival_core.decision import Forecast, decide
from archival_core.policy import ALLOW, DEFER, DENY, ObjectContext, PolicyRules, evaluate_candidate
from archival_core.pricing import load_pricing

pytestmark = pytest.mark.unit
P = load_pricing()
GIB = 2**30


def approx(value: Decimal, expected: float, tol: float = 1e-6) -> bool:
    return abs(float(value) - expected) <= tol


def cost(**kw):
    base = {
        "pricing": P,
        "size_bytes": GIB,
        "current_class": "STANDARD",
        "candidate_class": "STANDARD",
        "days_in_current_class": 365,
        "horizon_days": 30,
        "expected_accesses": 0,
    }
    base.update(kw)
    return expected_cost(**base)


def test_pricing_is_labelled_unverified():
    assert P.verified is False
    assert "not verified" in P.label.lower()
    assert set(P.classes) == {"STANDARD", "STANDARD_IA", "GLACIER"}


def test_standard_storage_one_gib_one_month():
    c = cost()
    assert approx(c.storage, 0.025)
    assert c.transition == c.early_exit == c.commitment_beyond_horizon == 0
    assert approx(c.monetary_total, 0.025)


def test_standard_access_charges():
    c = cost(expected_accesses=1000)
    assert approx(c.requests, 1000 * 0.0004 / 1000)
    assert c.retrieval == 0


def test_ia_minimum_billable_size():
    c = cost(size_bytes=100 * 1024, candidate_class="STANDARD_IA", horizon_days=60)
    expected_storage = 131072 / GIB * 0.0138 * 60 / 30
    assert approx(c.storage, expected_storage)
    assert any("minimum object size" in n for n in c.notes)


def test_ia_retrieval_per_gb():
    c = cost(candidate_class="STANDARD_IA", horizon_days=60, expected_accesses=4)
    assert approx(c.retrieval, 4 * 1 * 0.01)
    assert approx(c.requests, 4 * 0.001 / 1000)


def test_glacier_metadata_overhead_and_commitment():
    c = cost(candidate_class="GLACIER", horizon_days=30)
    overhead_month = 32768 / GIB * 0.0045 + 8192 / GIB * 0.025
    assert approx(c.metadata_overhead, overhead_month)
    # 90-day minimum: 60 days beyond the 30-day horizon are committed.
    assert approx(c.commitment_beyond_horizon, (0.0045 + overhead_month) * 60 / 30)
    assert approx(c.transition, 0.05 / 1000)


def test_glacier_restores_are_capped_by_copy_window():
    c = cost(candidate_class="GLACIER", current_class="GLACIER", horizon_days=30, expected_accesses=3)
    per_restore = 0.05 / 1000 + 0.01 + 0.025 * 2 / 30
    assert approx(c.restore, 3 * per_restore)
    many = cost(candidate_class="GLACIER", current_class="GLACIER", horizon_days=30, expected_accesses=100)
    assert approx(many.restore, 15 * per_restore)  # at most horizon / copy_days restores
    assert c.requests == 0 and c.retrieval == 0


def test_early_exit_from_ia():
    c = cost(current_class="STANDARD_IA", candidate_class="STANDARD", days_in_current_class=10)
    assert approx(c.early_exit, 20 / 30 * 0.0138)


def test_leaving_glacier_requires_restore():
    c = cost(current_class="GLACIER", candidate_class="STANDARD", days_in_current_class=200)
    assert approx(c.transition, 0.05 / 1000 + 0.01)
    assert c.early_exit == 0


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        cost(size_bytes=-1)
    with pytest.raises(ValueError):
        cost(horizon_days=0)
    with pytest.raises(ValueError):
        cost(candidate_class="DEEP_ARCHIVE")


# --------------------------------------------------------------------------- policy
RULES = PolicyRules(name="t", version=1)
CTX = ObjectContext(
    size_bytes=GIB,
    current_class="STANDARD",
    days_in_current_class=200,
    days_since_last_migration=None,
    history_days=180,
)


def test_keep_current_always_allowed():
    ev = evaluate_candidate(
        PolicyRules("p", 1, protected=True), CTX, "STANDARD", retrieval_delay_hours=0, uncertainty=None
    )
    assert ev.outcome == ALLOW


@pytest.mark.parametrize(
    ("rules", "ctx_kw", "unc", "expected", "validator"),
    [
        (PolicyRules("p", 1, protected=True), {}, 0.0, DENY, "protected"),
        (PolicyRules("p", 1, allowed_classes=("STANDARD", "STANDARD_IA")), {}, 0.0, DENY, "allowed_classes"),
        (PolicyRules("p", 1, max_retrieval_delay_hours=1), {}, 0.0, DENY, "retrieval_delay"),
        (RULES, {"days_in_current_class": 5}, 0.0, DEFER, "min_residency"),
        (RULES, {"days_since_last_migration": 3}, 0.0, DEFER, "cooldown"),
        (RULES, {"history_days": 3}, 0.0, DEFER, "history"),
        (RULES, {}, 0.9, DEFER, "uncertainty"),
        (RULES, {}, None, DEFER, "uncertainty"),
        (RULES, {"size_bytes": None}, 0.0, DEFER, "metadata"),
    ],
)
def test_validators(rules, ctx_kw, unc, expected, validator):
    ctx = ObjectContext(**{**CTX.__dict__, **ctx_kw})
    ev = evaluate_candidate(rules, ctx, "GLACIER", retrieval_delay_hours=5.0, uncertainty=unc)
    assert ev.outcome == expected
    assert any(r.validator == validator and r.outcome == expected for r in ev.results)
    assert ev.reasons


def test_policy_from_dict_fails_closed():
    with pytest.raises(ValueError):
        PolicyRules.from_dict("p", 1, {"unknown_field": 1})
    with pytest.raises(ValueError):
        PolicyRules.from_dict("p", 1, {"allowed_classes": ["TAPE"]})
    with pytest.raises(ValueError):
        PolicyRules.from_dict("p", 1, {"min_savings_usd": -1})


# --------------------------------------------------------------------------- decisions
def _decide(fc: Forecast, rules=RULES, ctx=CTX, **kw):
    return decide(object_key="k", ctx=ctx, forecast=fc, pricing=P, rules=rules, decided_at="t", **kw)


COLD = Forecast(p7=0.01, p30=0.02, expected_30=0.0, uncertainty=0.01, model_version="m")
HOT = Forecast(p7=1.0, p30=1.0, expected_30=150.0, uncertainty=0.01, model_version="m")


def test_cold_large_object_transitions_to_cheaper_class():
    d = _decide(COLD, ctx=ObjectContext(**{**CTX.__dict__, "size_bytes": 100 * GIB}))
    assert d.outcome == "TRANSITION"
    assert d.proposed_class in ("STANDARD_IA", "GLACIER")
    assert d.savings > 0
    assert d.receipt["selected"]["proposed_class"] == d.proposed_class
    assert len(d.receipt["candidates"]) == 3 and d.receipt["rejected_alternatives"]


def test_hot_object_keeps_standard_despite_cheaper_storage_price():
    d = _decide(HOT, ctx=ObjectContext(**{**CTX.__dict__, "size_bytes": 100 * GIB}))
    assert d.outcome == "KEEP"
    assert d.proposed_class == "STANDARD"


def test_protected_object_is_blocked_with_reason():
    d = _decide(
        COLD,
        rules=PolicyRules("legal", 1, protected=True),
        ctx=ObjectContext(**{**CTX.__dict__, "size_bytes": 100 * GIB}),
    )
    assert d.outcome == "BLOCKED"
    assert "POLICY_PROTECTED" in d.reason_codes
    assert "protected" in d.explanation


def test_retrieval_sla_blocks_glacier_but_allows_ia():
    d = _decide(
        COLD,
        rules=PolicyRules("fin", 1, max_retrieval_delay_hours=1),
        ctx=ObjectContext(**{**CTX.__dict__, "size_bytes": 100 * GIB}),
    )
    assert d.outcome == "TRANSITION"
    assert d.proposed_class == "STANDARD_IA"
    assert "RETRIEVAL_SLA" in d.reason_codes


def test_tiny_savings_keep_current_class():
    d = _decide(COLD, ctx=ObjectContext(**{**CTX.__dict__, "size_bytes": 10 * 1024}))
    assert d.outcome == "KEEP"
    assert "SAVINGS_BELOW_THRESHOLD" in d.reason_codes or "CURRENT_CLASS_LOWEST_EXPECTED_COST" in d.reason_codes


def test_cooldown_defers():
    ctx = ObjectContext(
        size_bytes=100 * GIB,
        current_class="STANDARD_IA",
        days_in_current_class=40,
        days_since_last_migration=5,
        history_days=180,
    )
    d = _decide(COLD, ctx=ctx)
    assert d.outcome == "DEFER"
    assert "MIGRATION_COOLDOWN" in d.reason_codes


def test_decision_is_reproducible():
    ctx = ObjectContext(**{**CTX.__dict__, "size_bytes": 50 * GIB})
    assert _decide(COLD, ctx=ctx).receipt == _decide(COLD, ctx=ctx).receipt
