# Research Plan

## 1. Objective

The objective is to evaluate whether an event-driven, policy-constrained, cost-aware archival framework improves cloud storage management compared with established strategies. The hypotheses below are tested. They do not presuppose a positive result.

## 2. Positioning against the references

| Aspect | Motta et al. 2026 (R1, read) | ArchivalIQ (proposed) |
|---|---|---|
| Prediction target | Direct multiclass tier (Cold, Warm, Hot) with cost-weight thresholds | Calibrated access probabilities (7/30 days) and expected count |
| Cost model | Storage + operations + transfer (Eq. 1) | Adds transition, restore, minimum billable size, minimum duration, early exit, metadata overhead and beyond-horizon commitments |
| Latency | Scaled constants (1200/800/400 ms) | Documented S3 retrieval semantics, including the restore requirement for Glacier Flexible Retrieval, plus a λ penalty and SLA policy |
| Constraints | None | Deterministic policy shield |
| Adaptation | Sliding-window retraining; the paper lists sudden changes as a limitation | Event-driven re-evaluation plus schedules |
| Migration control | Not addressed | Cooldown, savings thresholds, hysteresis |
| Uncertainty | Not addressed | Calibration plus a measured uncertainty assessment |
| Validation | Dropbox traces, offline | Offline traces, synthetic workloads, shadow mode and controlled AWS measurements |

The secondary paper (R2, TKDE 2026, uncertainty-aware online multi-step forecasting) **has not been obtained** (OD-1). No claim about its method is made. The uncertainty component stays provisional until it is reviewed.

**Novelty:** the capabilities in PRD §5 are *proposed engineering contributions*. Novelty claims require a literature review, planned in Phase 15, against at least the Review-0 references (Xing & Wang 2025; Agyekum et al. 2025; Nataraj & Nataraj 2025; Liu et al. SkyStore 2025; Khan et al. 2024 ×2; Liu et al. RLTiering 2023; Liu et al. 2021).

## 3. Research questions and hypotheses

| RQ | Question | H0 (null) | H1 | Primary metric |
|---|---|---|---|---|
| RQ1 | Does forecasting reduce total expected cost compared with fixed lifecycle rules? | Total cost of the proposed framework ≥ the best fixed lifecycle baseline | Proposed < best lifecycle baseline | Total cost (M-COST-TOTAL) |
| RQ2 | Does policy validation reduce unsafe archival decisions? | Policy violations with the shield = without it | Fewer with the shield | Policy violations (M-POLVIO) |
| RQ3 | Does event-driven evaluation improve adaptation to changing workloads? | Unexpected archived accesses and cost after a regime change are the same with schedule-only evaluation | Lower with events | M-UAA, cost after change |
| RQ4 | Does migration control reduce repeated transitions? | Repeated migrations are the same without cooldown and hysteresis | Fewer with them, at a total-cost penalty within tolerance | M-REPMIG, M-COST-TOTAL |
| RQ5 | Does uncertainty-aware decision making reduce unnecessary archival and retrieval events? | M-UAA and restores are the same without the uncertainty gate | Lower with the gate | M-UAA, M-RESTORE |

## 4. Strategies (RES-001)

1. **All-Standard:** every object stays in `STANDARD`.
2. **Age-based lifecycle:** transition after fixed ages (for example 30 days to Standard-IA, 90 days to Glacier). Several thresholds are tuned on validation data so the baseline is not weakened.
3. **Inactivity-based lifecycle:** transition after *k* days without access. *k* is tuned on validation data.
4. **Frequency threshold:** class chosen by access count in a trailing window. The thresholds are the cost-equilibrium points (R1 Eq. 2–3) computed with the shared pricing.
5. **Base-paper reproduction:** multiclass classifier with cost-aware labels and the w_c thresholds (R1 Eq. 5–7), implemented independently. Run with R1's Table 1 prices for reproduction and with the shared pricing for comparison.
6. **Intelligent-Tiering-inspired simulation:** a rule-based simulation of the documented access-tier behaviour, *clearly labelled as not AWS S3 Intelligent-Tiering itself*. Its rules and monitoring fee come from official documentation.
7. **Proposed framework:** the full decision pipeline (ARCHITECTURE §3).

Every strategy uses the same workload, pricing version, initial storage state, horizon and replay engine.

## 5. Datasets

See `docs/DATASET_CATALOG.md`. Results are reported separately per dataset and resolution. Synthetic results are always labelled as synthetic.

## 6. Experiments

- **E1 Prediction:** forecaster comparison (RES-003) on rolling-origin splits.
- **E2 Cost comparison:** the seven strategies (RES-004).
- **E3 Ablations (RES-005):** proposed framework minus each of forecasting (use the recency heuristic), cost optimisation (use threshold rules), policy constraints, event-driven adaptation (schedule only), cooldown and hysteresis, and the uncertainty gate.
- **E4 Sensitivity (RES-006):** storage price, retrieval price, object size, horizon, burst intensity, cooldown, minimum savings, retrieval-delay limit, uncertainty threshold.
- **E5 Regime change:** synthetic scenarios with known change points (RQ3).
- **E6 Live validation:** controlled AWS measurements of event delivery delay, recommendation latency and operation outcomes (RES-009).

The procedures are in `docs/EXPERIMENT_PROTOCOL.md`.

## 7. Threats to validity

- **Internal:** leakage (mitigated by point-in-time features and split gaps); tuning on test data (prohibited).
- **Construct:** the namespace-as-object assumption; the simulated initial storage class; prices taken at a single date.
- **External:** traces from 2013–2014 (Dropbox) and 2019–2020 (IBM, Twitter) may not represent current enterprise workloads. Controlled AWS workloads are not natural traffic.
- **Conclusion:** multiple comparisons. Effect sizes and confidence intervals are reported, not only p-values.

## 8. Integrity rules

No fabricated data or results. All negative and inconclusive results are reported (RES-008). Every figure is traceable to a run ID (RES-010).
