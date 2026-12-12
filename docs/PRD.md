# Product Requirements Document: ArchivalIQ

> **Predict access. Optimize costs. Archive with confidence.**

This document states what ArchivalIQ is and why it exists. Testable requirements and their IDs live in `docs/SRS.md`.

## 1. Problem

Enterprise applications keep large amounts of object data: backups, documents, logs, images, reports and historical records. Most of it becomes rarely accessed, but not at the same pace or permanently.

Lifecycle rules based on object age or inactivity cause two failures:

- **Premature archival.** Objects move to an archival class and are then needed again, which causes retrieval delay, restore charges and early-deletion charges.
- **Late archival.** Inactive objects stay in expensive storage longer than necessary.

Existing tiering approaches, including the base paper (Motta et al., 2026), do not fully address:

- administrator constraints such as retention, legal hold and retrieval SLAs;
- sudden changes in access behaviour, which the base paper lists as a limitation;
- prediction uncertainty;
- repeated migrations;
- AWS billing rules such as minimum durations, minimum billable size and transition charges;
- explanations that an administrator can audit.

## 2. Users

| Persona | Need |
|---|---|
| Cloud or storage administrator | Lower storage cost without breaking retention rules or retrieval SLAs. Must be able to justify every change. |
| Analyst or auditor (viewer) | Inspect costs, recommendations and history without being able to change anything. |
| Researcher or examiner | Reproduce experiments that compare the proposed framework with established baselines. |

## 3. Goals

1. Recommend, for each object, the storage class with the lowest expected total cost that every policy permits. Include "keep current class" as an option, and act only when the expected benefit is real.
2. Make every decision explainable and reproducible through a decision receipt.
3. Never let machine learning override a policy. When the system is unsure, fall back to the safe choice.
4. Prevent migration thrashing.
5. Adapt to access changes through events, backed by scheduled reconciliation.
6. Evaluate all of this honestly against strong baselines on real and synthetic workloads.

## 4. Non-goals

- Automatic deletion of objects or versions.
- Multi-cloud support (Azure, GCP).
- Replacing S3 Intelligent-Tiering. It is a baseline for comparison only.
- External AI/LLM services, mobile apps and payments.
- Claims of guaranteed savings or academic novelty before evidence exists.

## 5. Product capabilities

These are proposed engineering differentiators. Their effectiveness is a research question (`docs/RESEARCH_PLAN.md`), not an assumption.

| # | Capability | Summary | Main SRS IDs |
|---|---|---|---|
| 1 | Predictive Access Intelligence | Calibrated probabilities of access within 7 and 30 days, and the expected access count, instead of direct tier classification. | FR-FEAT-*, FR-FCST-* |
| 2 | Counterfactual Cost Simulator | Expected cost of keeping versus moving to each eligible class, by component. | FR-COST-* |
| 3 | Policy Shield | Deterministic validators that fail closed and cannot be overridden. | FR-POL-* |
| 4 | Uncertainty-Aware Decision Engine | Calibration, measured uncertainty and conservative fallback. | FR-UNC-*, FR-REC-007 |
| 5 | Anti-Thrashing Controller | Cooldown, savings thresholds, early-exit cost and hysteresis. | FR-MIG-* |
| 6 | Event-Driven Behavioural Adaptation | CloudTrail → EventBridge → SQS → worker, plus schedules. | FR-EVT-* |
| 7 | Storage Digital Twin and Research Laboratory | Metadata replay, what-if analysis and experiments on the same decision code. | FR-TWIN-*, FR-LAB-*, RES-* |

Supporting capabilities:

- **Decision receipts** (FR-REC-004).
- **What-if policy simulation** (FR-TWIN-002).
- **Shadow evaluation mode** (FR-EXEC-008).
- **Adaptive safety behaviour** (FR-REC-007).

## 6. Operating modes

`local` (sample and synthetic data, no AWS), `research` (historical datasets and experiments, no AWS) and `live` (allowlisted AWS resources, mutations off by default). The current mode and data provenance are always visible in the console. See SRS §2.4.

## 7. MVP and milestones

The full product is in scope. Delivery is staged by milestone in `TASKS.md`. The first academic milestone targets:

- the local foundation;
- dataset ingestion with synthetic fixtures;
- the cost and policy engine;
- forecasting;
- the local recommendation workflow with decision receipts;
- authentication and the core console pages.

## 8. Success criteria

The product is complete when every item of master directive §29 has evidence. Key measurable outcomes:

- Recommendations reproduce exactly from their decision receipts (FR-REC-004).
- Zero policy violations in executed operations (FR-POL-*, measured).
- Comparative experiments run on at least one public historical trace, if licensing permits, and on controlled synthetic workloads, with all seven baselines, ablations and sensitivity analyses (RES-*).
- Measured AWS results from the allowlisted test bucket are reported separately from simulated costs (RES-009).

## 9. Risks

| Risk | Mitigation |
|---|---|
| Dropbox trace licence unresolved | Draft a permission request; develop on synthetic fixtures; block import without a permission reference (FR-DATA-007). |
| Secondary paper unavailable | The uncertainty design is provisional; record it as OD-1. |
| Weekly aggregate data limits the features | Resolution-aware adapters; document the namespace-as-object assumption. |
| AWS cost overrun | No resources without approval; cost estimate first; Budgets alerts; teardown runbook. |
| Scope against academic timeline | Milestones in `TASKS.md`; vertical slices; no feature is removed permanently. |
