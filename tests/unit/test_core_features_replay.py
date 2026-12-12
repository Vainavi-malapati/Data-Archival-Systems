"""Features (no leakage), synthetic workload determinism, purged splits and replay fairness."""

from __future__ import annotations

import numpy as np
import pytest

from archival_core.defaults import DEFAULT_POLICIES, match_policy
from archival_core.features import FEATURE_NAMES, compute_features, future_labels
from archival_core.forecasting import classification_metrics, purged_split_plan
from archival_core.policy import PolicyRules
from archival_core.pricing import load_pricing
from archival_core.replay import AllStandard, FrequencyThreshold, run_replay
from archival_core.workload import WorkloadConfig, generate_workload

pytestmark = pytest.mark.unit


def test_features_ignore_future_days():
    counts = np.zeros((1, 40), dtype=int)
    counts[0, 10] = 3
    a = compute_features(counts, 20, np.array([0]), np.array([1e6]))
    counts[0, 25] = 99  # future relative to t=20
    b = compute_features(counts, 20, np.array([0]), np.array([1e6]))
    assert np.array_equal(a, b)
    f = dict(zip(FEATURE_NAMES, a[0], strict=True))
    assert f["count_30d"] == 3
    assert f["days_since_last_access"] == 9
    assert f["never_accessed"] == 0


def test_never_accessed_object():
    f = dict(
        zip(FEATURE_NAMES, compute_features(np.zeros((1, 30), int), 30, np.array([-5]), np.array([10]))[0], strict=True)
    )
    assert f["never_accessed"] == 1
    assert f["count_7d"] == 0


def test_labels_and_window_bounds():
    counts = np.ones((2, 50), dtype=int)
    assert list(future_labels(counts, 40, 7)) == [7, 7]
    with pytest.raises(ValueError):
        future_labels(counts, 45, 7)


def test_purged_splits_do_not_overlap_label_windows():
    plan = purged_split_plan(180, label_horizon=30)
    assert max(plan.train) + 30 <= min(plan.validation)
    assert max(plan.validation) + 30 <= min(plan.test)
    assert max(plan.test) + 30 <= 180
    with pytest.raises(ValueError):
        purged_split_plan(120, label_horizon=30)


def test_workload_is_deterministic_and_labelled():
    a = generate_workload(WorkloadConfig(seed=7, num_objects=50, days=150))
    b = generate_workload(WorkloadConfig(seed=7, num_objects=50, days=150))
    assert np.array_equal(a.counts, b.counts)
    assert [o.key for o in a.objects] == [o.key for o in b.objects]
    m = a.manifest()
    assert m["source_type"] == "SYNTHETIC"
    assert m["random_seed"] == 7
    assert m["event_count"] == int(a.counts.sum())
    assert all("SYN" in o.key for o in a.objects)
    for i, o in enumerate(a.objects):  # no accesses before creation
        if o.created_day > 0:
            assert a.counts[i, : o.created_day].sum() == 0
    roles = {o.demo_role for o in a.objects if o.demo_role}
    assert {"burst_candidate", "protected_record", "sla_limited_report", "recently_migrated"} <= roles


def test_policy_prefix_matching():
    prefixes = {k: v["prefixes"] for k, v in DEFAULT_POLICIES.items()}
    assert match_policy("finance/invoices/x.pdf", prefixes) == "finance-records"
    assert match_policy("compliance/records/a.pdf", prefixes) == "compliance-protected"
    assert match_policy("logs/a.log", prefixes) == "default"


def test_metrics_zero_denominators_are_null():
    m = classification_metrics(np.zeros(5, int), np.zeros(5))
    assert m["precision"] is None
    assert m["recall"] is None
    assert m["pr_auc"] is None
    assert m["roc_auc"] is None


def test_replay_all_standard_has_only_storage_cost_and_strategies_share_inputs():
    w = generate_workload(WorkloadConfig(seed=3, num_objects=40, days=150, include_demo_objects=False))
    pricing = load_pricing()
    rules = [PolicyRules.from_dict("default", 1, DEFAULT_POLICIES["default"]["rules"])] * len(w.objects)
    b1 = run_replay(w, pricing, rules, AllStandard())
    assert b1["metrics"]["migrations"] == 0
    assert b1["costs"]["restore"] == b1["costs"]["transition"] == 0
    assert b1["total_cost"] > 0
    b4 = run_replay(w, pricing, rules, FrequencyThreshold())
    assert b4["replay_days"] == b1["replay_days"]
    assert b4["metrics"]["migrations"] > 0
