"""Point-in-time access features from daily access counts (FR-FEAT-001..004).

Input is a daily-count matrix C (objects x days). Features "as of day t" use only C[:, :t]
(days strictly before t), so no future information can leak into a feature vector.
Daily resolution is the native resolution of the synthetic and event sources; no finer
timestamps are synthesised.
"""

from __future__ import annotations

import numpy as np

FEATURE_NAMES = (
    "age_days",
    "days_since_last_access",
    "never_accessed",
    "count_7d",
    "count_14d",
    "count_30d",
    "count_90d",
    "active_days_30d",
    "trend_7d_vs_30d",
    "mean_interval_days",
    "std_interval_days",
    "burstiness_30d",
    "log10_size_bytes",
)
FEATURE_SCHEMA_VERSION = "daily-v1"


def _window(counts: np.ndarray, t: int, days: int) -> np.ndarray:
    return counts[:, max(0, t - days) : t]


def compute_features(counts: np.ndarray, t: int, created_days: np.ndarray, sizes: np.ndarray) -> np.ndarray:
    """Return an (n_objects x len(FEATURE_NAMES)) float matrix using days [0, t)."""
    if t < 1 or t > counts.shape[1]:
        raise ValueError(f"t={t} outside history of {counts.shape[1]} days")
    n = counts.shape[0]
    past = counts[:, :t]
    created = np.asarray(created_days, dtype=float)
    observed_start = np.clip(created, 0, None)
    observed_span = np.maximum(t - observed_start, 0)

    c7 = _window(counts, t, 7).sum(axis=1)
    c14 = _window(counts, t, 14).sum(axis=1)
    w30 = _window(counts, t, 30)
    c30 = w30.sum(axis=1)
    c90 = _window(counts, t, 90).sum(axis=1)
    active30 = (w30 > 0).sum(axis=1)

    accessed = past > 0
    any_access = accessed.any(axis=1)
    last_idx = np.where(any_access, t - 1 - np.argmax(accessed[:, ::-1], axis=1), -1)
    since_last = np.where(any_access, t - last_idx - 1, observed_span)

    trend = c7 / 7.0 - (c30 - c7) / 23.0

    mean_int = np.empty(n)
    std_int = np.empty(n)
    w90 = _window(counts, t, 90)
    for i in range(n):
        days = np.flatnonzero(w90[i] > 0)
        if days.size >= 2:
            gaps = np.diff(days).astype(float)
            mean_int[i] = gaps.mean()
            std_int[i] = gaps.std()
        else:
            mean_int[i] = min(90.0, float(observed_span[i]))
            std_int[i] = 0.0

    mu = w30.mean(axis=1) if w30.shape[1] else np.zeros(n)
    sigma = w30.std(axis=1) if w30.shape[1] else np.zeros(n)
    denom = mu + sigma
    burst = np.divide(sigma - mu, denom, out=np.zeros(n), where=denom > 0)

    age = t - created
    return np.column_stack(
        [
            age,
            since_last,
            (~any_access).astype(float),
            c7,
            c14,
            c30,
            c90,
            active30,
            trend,
            mean_int,
            std_int,
            burst,
            np.log10(np.maximum(np.asarray(sizes, dtype=float), 1.0)),
        ]
    ).astype(float)


def history_days(t: int, created_days: np.ndarray) -> np.ndarray:
    """Days of observable history for each object as of t (bounded by the window)."""
    return np.clip(t - np.clip(np.asarray(created_days, dtype=float), 0, None), 0, None)


def future_labels(counts: np.ndarray, t: int, horizon: int) -> np.ndarray:
    """Accesses in days [t, t + horizon). Caller must ensure t + horizon <= days."""
    if t + horizon > counts.shape[1]:
        raise ValueError("label window exceeds the observed history")
    return counts[:, t : t + horizon].sum(axis=1)
