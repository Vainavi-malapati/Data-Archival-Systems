"""Research Laboratory: baseline comparison and ablation experiments with exports (RES-001..011).

The ArchivalIQ strategy's forecaster is trained on an INDEPENDENT synthetic workload
(`train_seed`), never on the evaluation workloads, so replay decisions cannot see future
accesses of the evaluated objects. Every strategy replays identical workloads, initial states,
pricing and horizon. All results (including unfavourable ones) are persisted and exported.
Costs are SIMULATED with the configured pricing assumptions; they are not AWS bill measurements.
"""

from __future__ import annotations

import csv
import json
import subprocess  # nosec B404 - used only for a fixed 'git rev-parse' call
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from app.services.common import REPO_ROOT, artifacts_dir, pricing
from archival_core.defaults import DEFAULT_POLICIES
from archival_core.forecasting import HeuristicForecaster, train_forecaster
from archival_core.policy import PolicyRules
from archival_core.replay import (
    COMPONENTS,
    AgeBased,
    AllStandard,
    ArchivalIQStrategy,
    FrequencyThreshold,
    InactivityBased,
    run_replay,
)
from archival_core.workload import WorkloadConfig, generate_workload

DEFAULT_CONFIG: dict[str, Any] = {
    "seeds": [101, 102, 103],
    "train_seed": 9001,
    "num_objects": 300,
    "days": 180,
    "start_day": 30,
    "decision_interval_days": 7,
    "ablations": ["no_cooldown", "no_policy", "heuristic_forecast"],
}
METRICS = ("migrations", "reversals", "unexpected_archived_accesses", "restores", "sla_violations", "policy_violations")
FIGURES = {
    "access_frequency_distribution.png": "Distribution of total accesses per object (evaluation workload, first seed).",
    "historical_access_patterns.png": "Daily accesses by behaviour profile (evaluation workload, first seed).",
    "forecasting_model_comparison.png": "Test-split PR-AUC and Brier score of forecasting models (independent training workload).",
    "storage_class_distribution.png": "Final storage-class distribution per strategy (first seed).",
    "total_cost_comparison.png": "Total simulated cost per strategy (mean and std over seeds).",
    "cost_component_breakdown.png": "Simulated cost components per strategy (mean over seeds).",
    "migration_comparison.png": "Migrations and migration reversals per strategy (mean over seeds).",
    "violation_comparison.png": "Policy violations, retrieval-SLA violations and unexpected archived accesses (mean over seeds).",
    "ablation_results.png": "Ablations of the proposed framework: total cost and migrations (mean over seeds).",
}


def _git_commit() -> str | None:
    try:
        out = subprocess.run(  # nosec B603 B607 - fixed argv, no user input
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607 - fixed argv; records code version only
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _rules_from(policies: dict[str, dict[str, Any]]) -> dict[str, PolicyRules]:
    return {k: PolicyRules.from_dict(k, int(v.get("version", 1)), v["rules"]) for k, v in policies.items()}


def run_experiment(
    experiment_id: str, config: dict[str, Any], policies: dict[str, dict[str, Any]] | None, progress=lambda p: None
) -> dict[str, Any]:
    cfg = {**DEFAULT_CONFIG, **(config or {})}
    started = time.time()
    price = pricing()
    policy_set = policies or {k: {"rules": v["rules"], "version": 1} for k, v in DEFAULT_POLICIES.items()}
    rules_map = _rules_from(policy_set)

    train_w = generate_workload(
        WorkloadConfig(
            seed=cfg["train_seed"], num_objects=cfg["num_objects"], days=cfg["days"], include_demo_objects=False
        )
    )
    bundle = train_forecaster(
        train_w.counts, train_w.created, train_w.sizes, version=f"exp-{experiment_id[:8]}", seed=cfg["train_seed"]
    )
    progress(0.1)

    def strategies():
        yield "B1", AllStandard()
        yield "B2", AgeBased()
        yield "B3", InactivityBased()
        yield "B4", FrequencyThreshold()
        yield "B5", ArchivalIQStrategy(bundle)
        if "no_cooldown" in cfg["ablations"]:
            yield (
                "A1",
                ArchivalIQStrategy(
                    bundle,
                    name="A1 ArchivalIQ without cooldown/residency",
                    rules_override={"cooldown_days": 0, "min_residency_days": 0},
                ),
            )
        if "no_policy" in cfg["ablations"]:
            yield (
                "A2",
                ArchivalIQStrategy(
                    bundle,
                    name="A2 ArchivalIQ without Policy Shield",
                    rules_override={
                        "protected": False,
                        "allowed_classes": ("STANDARD", "STANDARD_IA", "GLACIER"),
                        "max_retrieval_delay_hours": 1e9,
                    },
                ),
            )
        if "heuristic_forecast" in cfg["ablations"]:
            yield "A3", ArchivalIQStrategy(HeuristicForecaster(), name="A3 ArchivalIQ with heuristic forecast (no ML)")

    runs: list[dict[str, Any]] = []
    workloads = []
    total_steps = len(cfg["seeds"]) * len(list(strategies()))
    step = 0
    for seed in cfg["seeds"]:
        w = generate_workload(
            WorkloadConfig(seed=seed, num_objects=cfg["num_objects"], days=cfg["days"], include_demo_objects=False)
        )
        workloads.append(w)
        obj_rules = [rules_map.get(o.policy_key, rules_map["default"]) for o in w.objects]
        for code, strat in strategies():
            t0 = time.time()
            r = run_replay(
                w, price, obj_rules, strat, start_day=cfg["start_day"], decision_interval=cfg["decision_interval_days"]
            )
            r.update({"code": code, "seed": seed, "runtime_seconds": round(time.time() - t0, 2)})
            runs.append(r)
            step += 1
            progress(0.1 + 0.8 * step / total_steps)

    # Aggregate per strategy (mean / std over seeds), savings relative to B1 within each seed.
    b1 = {r["seed"]: r["total_cost"] for r in runs if r["code"] == "B1"}
    summary: dict[str, dict[str, Any]] = {}
    for code in dict.fromkeys(r["code"] for r in runs):
        rs = [r for r in runs if r["code"] == code]

        def ms(vals):
            a = np.array(vals, dtype=float)
            return {"mean": float(a.mean()), "std": float(a.std(ddof=1)) if len(a) > 1 else 0.0}

        summary[code] = {
            "strategy": rs[0]["strategy"],
            "total_cost": ms([r["total_cost"] for r in rs]),
            "relative_savings_vs_B1_pct": ms(
                [(b1[r["seed"]] - r["total_cost"]) / b1[r["seed"]] * 100 if b1[r["seed"]] else 0 for r in rs]
            ),
            "costs": {c: ms([r["costs"][c] for r in rs]) for c in COMPONENTS},
            "metrics": {k: ms([r["metrics"][k] for r in rs]) for k in METRICS},
        }
    ranking = sorted(summary, key=lambda c: summary[c]["total_cost"]["mean"])
    out_dir = artifacts_dir() / "experiments" / experiment_id
    out_dir.mkdir(parents=True, exist_ok=True)
    forecasting = {
        key: {name: m["test"] for name, m in bundle.metrics[key]["models"].items()}
        | {
            "selected": bundle.metrics[key]["selected"],
            "selected_calibrated_test": bundle.metrics[key]["selected_calibrated_test"],
        }
        for key in ("p7", "p30")
    }
    forecasting["expected_30"] = {n: m["test"] for n, m in bundle.metrics["expected_30"]["models"].items()}
    results = {
        "experiment_id": experiment_id,
        "config": cfg,
        "provenance": "SYNTHETIC",
        "disclaimer": "Simulated costs on synthetic workloads with demonstration pricing assumptions; not measured AWS charges.",
        "pricing": price.summary(),
        "policies": policy_set,
        "code_commit": _git_commit(),
        "forecaster": {
            "version": bundle.version,
            "selected": bundle.selected,
            "trained_on_seed": cfg["train_seed"],
            "test_metrics": forecasting,
            "splits": bundle.metrics["splits"],
        },
        "summary": summary,
        "ranking_by_total_cost": ranking,
        "runs": [{k: v for k, v in r.items() if k != "daily_cost"} for r in runs],
        "daily_cost_first_seed": {r["code"]: r["daily_cost"] for r in runs if r["seed"] == cfg["seeds"][0]},
        "runtime_seconds": round(time.time() - started, 1),
    }
    _write_exports(out_dir, results)
    _write_figures(out_dir, results, workloads[0], bundle)
    results["files"] = sorted(p.name for p in out_dir.iterdir() if p.is_file())
    (out_dir / "results.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf8")
    progress(1.0)
    return results


def _write_exports(out: Path, results: dict[str, Any]) -> None:
    with (out / "runs.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(
            ["code", "strategy", "seed", "total_cost", *[f"cost_{c}" for c in COMPONENTS], *METRICS, "runtime_seconds"]
        )
        for r in results["runs"]:
            w.writerow(
                [
                    r["code"],
                    r["strategy"],
                    r["seed"],
                    f"{r['total_cost']:.6f}",
                    *[f"{r['costs'][c]:.6f}" for c in COMPONENTS],
                    *[r["metrics"][k] for k in METRICS],
                    r["runtime_seconds"],
                ]
            )
    with (out / "summary.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "code",
                "strategy",
                "total_cost_mean",
                "total_cost_std",
                "savings_vs_B1_pct_mean",
                *[f"{k}_mean" for k in METRICS],
            ]
        )
        for code, s in results["summary"].items():
            w.writerow(
                [
                    code,
                    s["strategy"],
                    f"{s['total_cost']['mean']:.4f}",
                    f"{s['total_cost']['std']:.4f}",
                    f"{s['relative_savings_vs_B1_pct']['mean']:.2f}",
                    *[f"{s['metrics'][k]['mean']:.2f}" for k in METRICS],
                ]
            )


def _save(fig, out: Path, name: str) -> None:
    fig.text(
        0.01,
        0.005,
        "Synthetic workload · simulated costs (demonstration pricing assumptions)",
        fontsize=7,
        color="#64748b",
    )
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out / name, dpi=200)
    plt.close(fig)


def _write_figures(out: Path, results: dict[str, Any], workload, bundle) -> None:
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    teal, palette = "#0d9488", ["#0f172a", "#2563eb", "#0d9488", "#d97706", "#dc2626", "#7c3aed", "#16a34a", "#64748b"]
    summary = results["summary"]
    codes = list(summary)
    labels = [f"{c}" for c in codes]

    totals = workload.counts.sum(axis=1)
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.hist(np.log10(totals + 1), bins=30, color=teal)
    ax.set_xlabel("log10(total accesses + 1) per object")
    ax.set_ylabel("Objects")
    ax.set_title("Access-frequency distribution")
    _save(fig, out, "access_frequency_distribution.png")

    fig, ax = plt.subplots(figsize=(7, 3.6))
    profiles = sorted({o.profile for o in workload.objects})
    for k, p in enumerate(profiles):
        idx = [i for i, o in enumerate(workload.objects) if o.profile == p]
        ax.plot(workload.counts[idx].sum(axis=0), label=f"{p} ({len(idx)})", color=palette[k % len(palette)], lw=1)
    ax.set_xlabel("Day")
    ax.set_ylabel("Accesses per day")
    ax.set_yscale("symlog")
    ax.set_title("Historical access patterns by profile")
    ax.legend(fontsize=7, ncol=2)
    _save(fig, out, "historical_access_patterns.png")

    fig, axes = plt.subplots(1, 2, figsize=(8, 3.4))
    models = list(bundle.metrics["p30"]["models"])
    x = np.arange(len(models))
    for j, (metric, title) in enumerate(
        (("pr_auc", "PR-AUC (higher is better)"), ("brier", "Brier score (lower is better)"))
    ):
        for k, key in enumerate(("p7", "p30")):
            vals = [bundle.metrics[key]["models"][m]["test"][metric] or 0 for m in models]
            axes[j].bar(x + (k - 0.5) * 0.38, vals, 0.38, label=f"{key[1:]}-day target", color=palette[k + 1])
        axes[j].set_xticks(x, [m.replace("_", "\n") for m in models], fontsize=7)
        axes[j].set_title(title)
    axes[0].legend(fontsize=7)
    _save(fig, out, "forecasting_model_comparison.png")

    first = {r["code"]: r for r in results["runs"] if r["seed"] == results["config"]["seeds"][0]}
    fig, ax = plt.subplots(figsize=(7, 3.6))
    bottom = np.zeros(len(codes))
    for k, cls in enumerate(("STANDARD", "STANDARD_IA", "GLACIER")):
        vals = np.array([first[c]["final_class_distribution"].get(cls, 0) for c in codes])
        ax.bar(labels, vals, bottom=bottom, label=cls, color=palette[k + 1])
        bottom += vals
    ax.set_ylabel("Objects")
    ax.set_title("Final storage-class distribution")
    ax.legend(fontsize=7)
    _save(fig, out, "storage_class_distribution.png")

    fig, ax = plt.subplots(figsize=(7, 3.6))
    means = [summary[c]["total_cost"]["mean"] for c in codes]
    stds = [summary[c]["total_cost"]["std"] for c in codes]
    ax.bar(labels, means, yerr=stds, capsize=3, color=[teal if c == "B5" else "#94a3b8" for c in codes])
    ax.set_ylabel("Total simulated cost (USD)")
    ax.set_title("Total cost comparison")
    _save(fig, out, "total_cost_comparison.png")

    fig, ax = plt.subplots(figsize=(7, 3.6))
    bottom = np.zeros(len(codes))
    for k, comp in enumerate(COMPONENTS):
        vals = np.array([summary[c]["costs"][comp]["mean"] for c in codes])
        ax.bar(labels, vals, bottom=bottom, label=comp, color=palette[k % len(palette)])
        bottom += vals
    ax.set_ylabel("USD")
    ax.set_title("Cost-component breakdown")
    ax.legend(fontsize=7, ncol=2)
    _save(fig, out, "cost_component_breakdown.png")

    fig, ax = plt.subplots(figsize=(7, 3.6))
    x = np.arange(len(codes))
    for k, m in enumerate(("migrations", "reversals")):
        ax.bar(
            x + (k - 0.5) * 0.38, [summary[c]["metrics"][m]["mean"] for c in codes], 0.38, label=m, color=palette[k + 1]
        )
    ax.set_xticks(x, labels)
    ax.set_title("Migration count comparison")
    ax.legend(fontsize=7)
    _save(fig, out, "migration_comparison.png")

    fig, ax = plt.subplots(figsize=(7, 3.6))
    ms = ("policy_violations", "sla_violations", "unexpected_archived_accesses")
    for k, m in enumerate(ms):
        ax.bar(
            x + (k - 1) * 0.27,
            [summary[c]["metrics"][m]["mean"] + 0.0 for c in codes],
            0.27,
            label=m.replace("_", " "),
            color=palette[k + 3],
        )
    ax.set_xticks(x, labels)
    ax.set_yscale("symlog")
    ax.set_title("Policy and SLA violation comparison")
    ax.legend(fontsize=7)
    _save(fig, out, "violation_comparison.png")

    abl = [c for c in codes if c == "B5" or c.startswith("A")]
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.4))
    axes[0].bar(abl, [summary[c]["total_cost"]["mean"] for c in abl], color=palette[2])
    axes[0].set_title("Total simulated cost (USD)")
    axes[1].bar(abl, [summary[c]["metrics"]["migrations"]["mean"] for c in abl], color=palette[1])
    axes[1].set_title("Migrations")
    _save(fig, out, "ablation_results.png")

    (out / "figures.json").write_text(
        json.dumps({"captions": FIGURES, "experiment_id": results["experiment_id"]}, indent=2), encoding="utf8"
    )
