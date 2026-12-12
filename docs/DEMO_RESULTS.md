# Demonstration Results (actual outputs)

Every number below was produced by executed code on 2026-12-12. None is hand-entered or tuned.

- **Source:** experiment `6a5d6a8f-6cb8-40bc-9038-7bff13642d4f`, run through the Research laboratory API on the local Docker stack.
- **Files:** exported to `docs/results/` (`summary.csv`, `runs.csv`, `results.json` and nine PNG figures).

> **Scope of these results.**
> - All workloads are **SYNTHETIC**, from the seeded generator.
> - All costs are **SIMULATED** with **demonstration pricing assumptions that are not verified AWS prices** (`configs/pricing/demo-ap-south-1-v1.toml`, `verified = false`).
> - They are not measured AWS bill reductions and must not be presented as such.
> - The Motta et al. (2026) base-paper strategy is **not** reproduced, because its dataset licence is unresolved.

## 1. Experiment configuration

| Setting | Value |
|---|---|
| Evaluation workloads | 3 independent seeds (101, 102, 103), 300 objects × 180 days each |
| Forecaster training | A separate workload (seed 9001); never sees the evaluation workloads |
| Replay | Days 30–179 (150 days); all objects start in STANDARD; decisions every 7 days; event-driven reactions for B3 and B5 |
| Policies | The three default policies (default, finance-records with a 1 h retrieval SLA, compliance-protected) |
| Runtime | 168 s on the 8 GB laptop (one worker, scikit-learn `n_jobs=2`, worker memory limit 1.5 GB; peak observed worker memory about 140 MiB idle) |

## 2. Strategy comparison (mean ± sample std over 3 seeds)

| Code | Strategy | Total cost (USD) | Savings vs B1 | Migrations | Reversals | Unexpected archived accesses | SLA violations | Policy violations |
|---|---|---|---|---|---|---|---|---|
| B1 | All Standard | 453.64 ± 13.99 | 0.0% | 0 | 0 | 0 | 0 | 0 |
| B2 | Age-based lifecycle (30/90 d) | 230.28 ± 111.61 | 49.4% | 308.7 | 0 | 18,149.3 | 2,193.3 | 87.3 |
| B3 | Inactivity-based (30/90 d, promote on access) | 256.42 ± 18.74 | 43.4% | 462.0 | 168.7 | 54.0 | 9.0 | 59.3 |
| B4 | Frequency threshold (≥3 per 30 d hot) | 201.34 ± 24.78 | 55.5% | 522.3 | 191.3 | 469.7 | 69.3 | 96.3 |
| **B5** | **ArchivalIQ (proposed)** | **182.19 ± 31.34** | **59.7%** | **95.7** | **10.7** | **78.7** | **0** | **0** |
| A1 | B5 without cooldown/residency | 182.25 ± 31.16 | 59.7% | 96.3 | 11.3 | 58.7 | 0 | 0 |
| A2 | B5 without Policy Shield | 182.19 ± 31.34 | 59.7% | 95.7 | 10.7 | 78.7 | 0 | 0 |
| A3 | B5 with heuristic forecast (no ML, no uncertainty gate) | **149.26 ± 17.65** | **67.0%** | 125.0 | 14.3 | 164.0 | 0 | 0 |

Cost components (mean USD):

| Code | Storage | Retrieval | Restore | Transition | Early exit | Commitment |
|---|---|---|---|---|---|---|
| B1 | 453.64 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| B2 | 94.59 | 29.76 | 105.46 | 0.01 | 0.18 | 0.27 |
| B3 | 227.29 | 13.13 | 1.80 | 1.55 | 7.57 | 5.07 |
| B4 | 126.26 | 16.05 | 18.72 | 14.23 | 16.85 | 9.22 |
| B5 | 153.97 | 0.00 | 16.33 | 5.73 | 2.51 | 3.64 |
| A1 | 154.83 | 0.00 | 15.33 | 5.74 | 2.71 | 3.64 |
| A2 | 153.97 | 0.00 | 16.33 | 5.73 | 2.51 | 3.64 |
| A3 | 110.64 | 0.00 | 32.19 | 1.78 | 1.32 | 3.33 |

## 3. Findings, including negative ones

1. **B5 against the lifecycle baselines.** B5 had the lowest mean total cost of the five main strategies B1–B5 (59.7% below All-Standard). It also had 0 policy and 0 SLA violations, compared with 59–96 policy violations for B2–B4. It made 3.2–5.5× fewer migrations than B2–B4 and about 16× fewer reversals than B3 and B4.
2. **B5 vs B4 is not conclusive.** The B4–B5 gap (201.34 vs 182.19) is smaller than the seed-to-seed spread (std 24.8 and 31.3). With only 3 seeds no significance test was run. The claim "B5 is cheaper than B4" is **not established**.
3. **Negative result: the ML forecaster did not beat the heuristic forecast inside the decision engine.**
   - A3 (moving-average forecast, no ML, no uncertainty gate) was about 18% cheaper than B5.
   - A3 archived more aggressively: 125 vs 96 migrations and 164 vs 79 unexpected archived accesses.
   - In B5, the uncertainty gate and the calibrated probabilities keep objects in STANDARD that turn out to be cheaper to archive under these prices.
   - On these synthetic workloads, the extra caution costs more than the archive-access charges it avoids. This is a genuine finding and must be reported.
4. **The cooldown ablation (A1) had a negligible effect** on cost and migrations (+0.6 migrations, +0.7 reversals). The minimum-savings threshold already suppresses most thrashing in these workloads.
5. **The Policy Shield ablation (A2) was uninformative:** its results are identical to B5.
   - Likely explanation (not yet verified per object): in the evaluation workloads the protected (compliance) and SLA-limited (finance) objects are small (median sizes of about 2 MB, 400 KB and 30 MB in the generator), so their potential savings probably never pass the minimum-savings threshold.
   - The Policy Shield therefore never binds for B5 there. B2–B4 still violate those policies (they ignore policy), which is why their violation counts are non-zero.
   - Showing the Policy Shield's effect needs workloads with large protected objects, like the 45 GB demo legal-hold record, which the live demo blocks.
6. **B2 is highly variable** (std 111.61). Age-based archival is cheap when old objects are cold and very expensive when they are not: one seed produced over 18k archived accesses on average.

## 4. Forecasting evaluation (actual test-split metrics)

These are measured on the independent training workload (seed 9001), using purged chronological splits: train snapshots days 28–74, validation days 105–115, test days 145–150. Columns marked "7 d" are for the 7-day target and "30 d" for the 30-day target.

| Model | 7 d PR-AUC | 7 d Brier | 30 d PR-AUC | 30 d Brier | 30 d F1 |
|---|---|---|---|---|---|
| Recency heuristic | 0.817 | 0.125 | 0.904 | 0.149 | 0.817 |
| Moving average | 0.869 | 0.113 | 0.895 | 0.160 | 0.826 |
| Logistic Regression | 0.912 | 0.087 | 0.934 | 0.128 | 0.834 |
| Random Forest | 0.915 | 0.082 | 0.932 | 0.130 | 0.817 |

- **Selected model:** Random Forest for both targets, chosen by validation Brier score.
- **After isotonic calibration on validation (test split):** 7-day PR-AUC 0.896, Brier 0.080; 30-day PR-AUC 0.915, Brier 0.129, ECE 0.057.
- **Comparison of the two ML models:** Logistic Regression and Random Forest perform almost equally.
- **Comparison with baselines:** both ML models beat the heuristic baselines on probability quality (Brier). As finding 3 shows, this did not translate into lower decision cost.

The model trained on the live demo dataset (version `fc-20261212-…`, shown on the Access intelligence page) has similar metrics, for example 30-day calibrated PR-AUC 0.928 and Brier 0.132. Its exact values depend on the generated dataset.

## 5. Demo-dataset recommendation outcomes (seed 20261212, 300 objects, 180 days)

From the final rehearsal: 49 TRANSITION, 226 KEEP, 24 DEFER, 1 BLOCKED. The estimated potential savings shown on the dashboard come from the expected-cost model over the 90-day policy horizon.

| Demo object | Recommendation | Why |
|---|---|---|
| `logs/archive/payment-gateway-SYN-2026-05.log.gz` | TRANSITION → GLACIER, then KEEP after a 60-event live burst | Dormant 3.2 GB log; the burst raised the forecast and the event-triggered re-evaluation changed the decision |
| `compliance/legal-hold/contract-SYN-0001.pdf` | BLOCKED | GLACIER is cheapest but the object is protected |
| `reports/finance/quarterly-board-pack-SYN-2026-Q2.pdf` | KEEP | Periodic access under the 1 h retrieval SLA (GLACIER not permitted); the receipt shows the full cost comparison |
| `backups/db/nightly-SYN-2026-10-28.tar.gz` | DEFER | Moved to Standard-IA 10 days ago; cooldown and minimum residency |
| `logs/app-server-legacy/…/app-SYN-legacy.log.gz` | TRANSITION → STANDARD | Archived object accessed again (unexpected archive access) |
| `media/images/homepage-hero-SYN.webp` | KEEP | Hot object |

## 6. Measured application performance (local, not AWS)

| Measurement | Result |
|---|---|
| Demo generation + model training + 300 recommendations (from the UI) | 17.7 s |
| Full experiment (3 seeds × 8 strategies) | 168 s |
| Live burst → re-evaluated recommendation visible in the UI | observed within the 9 s wait of the scripted rehearsal (worker poll 2 s, UI poll 2 s) |
| Automated tests | 145 passed (see `docs/MEMORY.md`) |

## 7. Figures

The following figures are in `docs/results/` and are also served by the Results page:

- `access_frequency_distribution.png`
- `historical_access_patterns.png`
- `forecasting_model_comparison.png`
- `storage_class_distribution.png`
- `total_cost_comparison.png`
- `cost_component_breakdown.png`
- `migration_comparison.png`
- `violation_comparison.png`
- `ablation_results.png`

Every figure carries the caption "Synthetic workload · simulated costs".
