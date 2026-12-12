"""Access forecasting: baselines, Logistic Regression and Random Forest (FR-FCST-*, FR-UNC-*).

Targets (daily resolution): any access within the next 7 days, any access within the next
30 days, and the number of accesses within the next 30 days.

Splits are chronological and *purged*: every training label window ends before the first
validation snapshot, and every validation label window ends before the first test snapshot,
so no label window crosses a split boundary. Preprocessing is fitted on training rows only.

Uncertainty (provisional, OD-1): the dispersion (standard deviation) of the Random Forest
trees' 30-day access probabilities. Its relationship with error is reported on the
validation split; it is not presented as a calibrated confidence score.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from archival_core.features import (
    FEATURE_NAMES,
    FEATURE_SCHEMA_VERSION,
    compute_features,
    future_labels,
)

HORIZONS = (7, 30)
N_JOBS = 2  # bounded CPU parallelism for an 8 GB laptop
_IDX = {name: i for i, name in enumerate(FEATURE_NAMES)}


# --------------------------------------------------------------------------- baselines
class RecencyBaseline:
    """P(access within h) = exp(-days_since_last_access / h)."""

    def __init__(self, horizon: int) -> None:
        self.horizon = horizon

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        p = np.exp(-X[:, _IDX["days_since_last_access"]] / self.horizon)
        return np.column_stack([1 - p, p])


class MovingAverageBaseline:
    """Poisson rate from the trailing 30-day count: P = 1 - exp(-rate * h)."""

    def __init__(self, horizon: int) -> None:
        self.horizon = horizon

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        rate = X[:, _IDX["count_30d"]] / 30.0
        p = 1 - np.exp(-rate * self.horizon)
        return np.column_stack([1 - p, p])


class MovingAverageCount:
    """Expected 30-day accesses = trailing 30-day count."""

    def predict(self, X: np.ndarray) -> np.ndarray:
        return X[:, _IDX["count_30d"]].astype(float)


# --------------------------------------------------------------------------- metrics
def _safe_div(a: float, b: float) -> float | None:
    return None if b == 0 else a / b


def classification_metrics(y: np.ndarray, p: np.ndarray, threshold: float = 0.5) -> dict[str, Any]:
    y = y.astype(int)
    pred = (p >= threshold).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    f1 = None
    if precision is not None and recall is not None and (precision + recall) > 0:
        f1 = 2 * precision * recall / (precision + recall)
    both = len(np.unique(y)) == 2
    # Expected calibration error over 10 equal-width bins (empty bins skipped).
    bins = np.clip((p * 10).astype(int), 0, 9)
    ece, reliability = 0.0, []
    for b in range(10):
        mask = bins == b
        if mask.any():
            conf, acc = float(p[mask].mean()), float(y[mask].mean())
            ece += mask.mean() * abs(acc - conf)
            reliability.append({"bin": b, "mean_predicted": conf, "observed_rate": acc, "n": int(mask.sum())})
    return {
        "n": len(y),
        "positive_rate": float(y.mean()) if len(y) else None,
        "accuracy": _safe_div(tp + tn, len(y)),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "pr_auc": float(average_precision_score(y, p)) if y.sum() > 0 else None,
        "roc_auc": float(roc_auc_score(y, p)) if both else None,
        "brier": float(np.mean((p - y) ** 2)) if len(y) else None,
        "ece": float(ece),
        "reliability": reliability,
        "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
    }


def regression_metrics(y: np.ndarray, yhat: np.ndarray) -> dict[str, Any]:
    err = yhat - y
    return {
        "n": len(y),
        "mae": float(np.mean(np.abs(err))) if len(y) else None,
        "rmse": float(np.sqrt(np.mean(err**2))) if len(y) else None,
        "mean_actual": float(np.mean(y)) if len(y) else None,
    }


# --------------------------------------------------------------------------- dataset
@dataclass(frozen=True)
class SplitPlan:
    train: tuple[int, ...]
    validation: tuple[int, ...]
    test: tuple[int, ...]

    def as_dict(self) -> dict[str, list[int]]:
        return {"train": list(self.train), "validation": list(self.validation), "test": list(self.test)}


def purged_split_plan(days: int, *, label_horizon: int = 30, min_t: int = 28) -> SplitPlan:
    """Chronological snapshot days such that label windows never cross split boundaries."""
    test_end = days - label_horizon
    test_start = test_end - 5
    val_end = test_start - label_horizon
    val_start = val_end - 10
    train_end = val_start - label_horizon
    if train_end < min_t + 10:
        raise ValueError(
            f"{days} days of history is too short for purged splits with a {label_horizon}-day "
            f"target; need at least {min_t + 10 + 3 * label_horizon + 15} days"
        )
    return SplitPlan(
        train=tuple(range(min_t, train_end + 1, 2)),
        validation=tuple(range(val_start, val_end + 1)),
        test=tuple(range(test_start, test_end + 1)),
    )


def build_rows(counts: np.ndarray, created: np.ndarray, sizes: np.ndarray, snapshots: tuple[int, ...]):
    X, y7, y30, n30 = [], [], [], []
    for t in snapshots:
        alive = (t - np.asarray(created)) >= 1  # object existed before the snapshot
        if not alive.any():
            continue
        feats = compute_features(counts, t, created, sizes)[alive]
        f7 = future_labels(counts, t, 7)[alive]
        f30 = future_labels(counts, t, 30)[alive]
        X.append(feats)
        y7.append((f7 > 0).astype(int))
        y30.append((f30 > 0).astype(int))
        n30.append(f30.astype(float))
    return np.vstack(X), np.concatenate(y7), np.concatenate(y30), np.concatenate(n30)


# --------------------------------------------------------------------------- bundle
@dataclass
class ForecastBundle:
    version: str
    feature_names: tuple[str, ...]
    feature_schema_version: str
    classifiers: dict[str, Any]  # selected classifier per horizon key ("p7", "p30")
    calibrators: dict[str, IsotonicRegression]
    count_model: Any
    dispersion_model: RandomForestClassifier
    selected: dict[str, str]
    metrics: dict[str, Any] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)

    def predict(self, X: np.ndarray) -> dict[str, np.ndarray]:
        out: dict[str, np.ndarray] = {}
        for key, model in self.classifiers.items():
            raw = model.predict_proba(X)[:, 1]
            out[key] = np.clip(self.calibrators[key].predict(raw), 0.0, 1.0)
        out["p30"] = np.maximum(out["p30"], out["p7"])  # access within 7 days implies within 30
        out["expected_30"] = np.maximum(self.count_model.predict(X), 0.0)
        trees = np.stack([t.predict_proba(X)[:, 1] for t in self.dispersion_model.estimators_])
        out["uncertainty"] = trees.std(axis=0)
        return out


def train_forecaster(
    counts: np.ndarray,
    created: np.ndarray,
    sizes: np.ndarray,
    *,
    version: str,
    seed: int = 42,
) -> ForecastBundle:
    """Train, select (validation), calibrate (validation) and evaluate (test) all models."""
    plan = purged_split_plan(counts.shape[1])
    Xtr, y7tr, y30tr, n30tr = build_rows(counts, created, sizes, plan.train)
    Xva, y7va, y30va, n30va = build_rows(counts, created, sizes, plan.validation)
    Xte, y7te, y30te, n30te = build_rows(counts, created, sizes, plan.test)
    labels = {"p7": (y7tr, y7va, y7te, 7), "p30": (y30tr, y30va, y30te, 30)}

    rf_params = {"n_estimators": 120, "max_depth": 10, "min_samples_leaf": 5, "n_jobs": N_JOBS, "random_state": seed}
    lr_params = {"max_iter": 2000}
    metrics: dict[str, Any] = {
        "splits": plan.as_dict(),
        "rows": {"train": len(Xtr), "validation": len(Xva), "test": len(Xte)},
    }
    classifiers, calibrators, selected = {}, {}, {}
    rf30 = None

    for key, (ytr, yva, yte, h) in labels.items():
        candidates: dict[str, Any] = {
            "recency_heuristic": RecencyBaseline(h),
            "moving_average": MovingAverageBaseline(h),
            "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(**lr_params)).fit(Xtr, ytr),
            "random_forest": RandomForestClassifier(**rf_params).fit(Xtr, ytr),
        }
        if key == "p30":
            rf30 = candidates["random_forest"]
        table = {}
        for name, model in candidates.items():
            table[name] = {
                "validation": classification_metrics(yva, model.predict_proba(Xva)[:, 1]),
                "test": classification_metrics(yte, model.predict_proba(Xte)[:, 1]),
            }
        # Selection on validation Brier score only (test data is never used for selection).
        best = min(table, key=lambda m: table[m]["validation"]["brier"])
        cal = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        cal.fit(candidates[best].predict_proba(Xva)[:, 1], yva)
        p_test = np.clip(cal.predict(candidates[best].predict_proba(Xte)[:, 1]), 0, 1)
        classifiers[key], calibrators[key], selected[key] = candidates[best], cal, best
        metrics[key] = {
            "models": table,
            "selected": best,
            "selected_calibrated_test": classification_metrics(yte, p_test),
        }

    count_candidates = {
        "moving_average": MovingAverageCount(),
        "random_forest_regressor": RandomForestRegressor(
            n_estimators=80, max_depth=10, min_samples_leaf=5, n_jobs=N_JOBS, random_state=seed
        ).fit(Xtr, n30tr),
    }
    count_table = {
        name: {
            "validation": regression_metrics(n30va, m.predict(Xva)),
            "test": regression_metrics(n30te, m.predict(Xte)),
        }
        for name, m in count_candidates.items()
    }
    best_count = min(count_table, key=lambda m: count_table[m]["validation"]["mae"])
    selected["expected_30"] = best_count
    metrics["expected_30"] = {"models": count_table, "selected": best_count}

    # Validation evidence for the dispersion-based uncertainty measure.
    disp_va = np.stack([t.predict_proba(Xva)[:, 1] for t in rf30.estimators_]).std(axis=0)
    p_va = np.clip(calibrators["p30"].predict(classifiers["p30"].predict_proba(Xva)[:, 1]), 0, 1)
    sq = (p_va - y30va) ** 2
    edges = np.quantile(disp_va, [0, 1 / 3, 2 / 3, 1])
    buckets = []
    for i in range(3):
        mask = (disp_va >= edges[i]) & (disp_va <= edges[i + 1])
        buckets.append(
            {
                "range": [float(edges[i]), float(edges[i + 1])],
                "n": int(mask.sum()),
                "brier": float(sq[mask].mean()) if mask.any() else None,
            }
        )
    metrics["uncertainty_validation"] = {
        "method": "std of Random Forest tree probabilities for the 30-day target",
        "brier_by_dispersion_tercile": buckets,
    }

    return ForecastBundle(
        version=version,
        feature_names=FEATURE_NAMES,
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        classifiers=classifiers,
        calibrators=calibrators,
        count_model=count_candidates[best_count],
        dispersion_model=rf30,
        selected=selected,
        metrics=metrics,
        params={
            "random_forest": rf_params,
            "logistic_regression": lr_params,
            "seed": seed,
            "days": int(counts.shape[1]),
        },
    )


class HeuristicForecaster:
    """Forecast without machine learning (ablation): moving-average rates, zero uncertainty."""

    version = "heuristic-moving-average"

    def predict(self, X: np.ndarray) -> dict[str, np.ndarray]:
        rate = X[:, _IDX["count_30d"]] / 30.0
        return {
            "p7": 1 - np.exp(-rate * 7),
            "p30": 1 - np.exp(-rate * 30),
            "expected_30": rate * 30,
            "uncertainty": np.zeros(len(X)),
        }
