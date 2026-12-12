# Requirements Traceability Matrix

Status values: `Planned` â†’ `In progress` â†’ `Implemented` (code exists) â†’ `Verified` (the verification method passed and the evidence is listed).

## 1. Abstract and Review-0 objectives â†’ requirements

| Source | Objective | SRS requirements | Spec |
|---|---|---|---|
| Abstract | Process access-log metadata (frequency, recency, age, size, intervals) | FR-EVT-001..004, FR-FEAT-001..005, FR-DATA-001 | 02, 03, 07 |
| Abstract | Estimate the likelihood of future access | FR-FCST-001..007, FR-UNC-001..003 | 03 |
| Abstract | Cost-aware engine comparing keep vs move (storage, retrieval, transition, latency) | FR-COST-001..008, FR-REC-001..002 | 04, 05 |
| Abstract | Policy validation: retention, legal hold, minimum duration, retrieval-delay limits | FR-POL-001..007 | 04 |
| Abstract | Explanation and estimated cost impact per recommendation | FR-REC-003..005 | 05 |
| Abstract | Interoperating data-collection, analysis, policy and recommendation services | ARCHITECTURE Â§2, NFR-MAIN-001, FR-OPS-007 | 01, 05 |
| Abstract | Evaluation on simulated or anonymised workloads vs fixed lifecycle (cost, unnecessary retrievals, prediction, compliance, decision latency) | RES-001..011, FR-TWIN-*, FR-LAB-* | 09, 10 |
| Review-0 O1 | Monitor and record object access patterns | FR-OBJ-*, FR-EVT-* | 07 |
| Review-0 O2 | Extract frequency, recency, age, size and trend | FR-FEAT-002..003 | 03 |
| Review-0 O3 | Forecast future access | FR-FCST-* | 03 |
| Review-0 O4 | Cost model (storage, retrieval, migration) | FR-COST-* | 04 |
| Review-0 O5 | Event-driven policy for adaptive archival | FR-EVT-006..007 | 07 |
| Review-0 O6 | Reduce expenditure and repeated migrations | FR-MIG-001..004, RES-004 | 04, 05, 10 |
| Review-0 O7 | Evaluate with forecasting and storage-management metrics | RES-003..004 | 10 |

## 2. Product capabilities â†’ requirements

| Capability | Requirements |
|---|---|
| 1 Predictive Access Intelligence | FR-FEAT-*, FR-FCST-* |
| 2 Counterfactual Cost Simulator | FR-COST-003..007 |
| 3 Policy Shield | FR-POL-001..007 |
| 4 Uncertainty-Aware Decision Engine | FR-UNC-001..003, FR-REC-007 |
| 5 Anti-Thrashing Controller | FR-MIG-001..004 |
| 6 Event-Driven Behavioural Adaptation | FR-EVT-001..009 |
| 7 Digital Twin and Research Laboratory | FR-TWIN-001..003, FR-LAB-001..004 |
| Decision receipts | FR-REC-004 |
| What-if policy simulation | FR-TWIN-002 |
| Shadow evaluation mode | FR-EXEC-008 |
| Adaptive safety behaviour | FR-REC-007, FR-COST-008, FR-UNC-003 |

## 3. Requirement â†’ implementation â†’ verification

### 3.1 Spec 01: project foundation

| Req | Implementation | Verification | Status |
|---|---|---|---|
| FR-OPS-001 | `docker-compose.yml`, `infrastructure/docker/Dockerfile` | Compose run recorded in `docs/MEMORY.md` | Verified (MEMORY 2026-12-12) |
| FR-OPS-002 | `backend/app/api/v1/health.py` (`/health/live`) | `tests/integration/test_health_api.py`, `tests/unit/test_readiness.py`, `tests/unit/test_security_headers.py` | Verified (MEMORY 2026-12-12) |
| FR-OPS-003 | `backend/app/services/health.py`, `/health/ready` | `tests/integration/test_health_api.py` (ready, DB down, worker stale or missing, migrations) | Verified (MEMORY 2026-12-12) |
| FR-OPS-004 | `backend/app/worker/heartbeat.py` | `tests/integration/test_worker.py` | Verified (MEMORY 2026-12-12) |
| FR-OPS-005 | `frontend/js/components/shell.js`, `/system/info` | `tests/e2e/test_system_health.py` | Verified (MEMORY 2026-12-12) |
| FR-OPS-006, SEC-CFG-001..003 | `backend/app/config.py` | `tests/unit/test_config.py` | Verified (MEMORY 2026-12-12) |
| FR-OPS-007 | `backend/app/jobs/queue.py`, `backend/app/worker/runner.py` | `tests/integration/test_job_queue.py` | Verified (MEMORY 2026-12-12) |
| FR-OPS-008, SEC-SECRET-001 (logs) | `backend/app/observability/logging.py`, request-ID middleware | `tests/unit/test_logging.py`, `tests/integration/test_health_api.py` | Verified (MEMORY 2026-12-12) |
| FR-OPS-009, FR-UI-003 (health page) | `frontend/app/system-health.html`, `frontend/js/pages/system-health.js` | `tests/e2e/test_system_health.py` | Verified (MEMORY 2026-12-12) |
| FR-AUD-001 (worker lifecycle subset) | `backend/app/worker/runner.py` â†’ `audit_logs` | `tests/integration/test_worker.py` | Verified (MEMORY 2026-12-12) |
| SEC-HDR-001 | `backend/app/middleware/security_headers.py` | `tests/unit/test_security_headers.py` | Verified (MEMORY 2026-12-12) |
| SEC-DEP-001, NFR-MAIN-002 | `requirements/*.txt`, `.github/workflows/ci.yml` | CI plus local run | Verified (MEMORY 2026-12-12) |
| FR-UI-005 (theme and keyboard subset), NFR-USE-002 | `frontend/css/*`, `frontend/js/components/theme.js` | `tests/e2e/test_system_health.py` | Verified (MEMORY 2026-12-12) |

### 3.2 Later specs

Every remaining SRS ID is `Planned`. Each spec's `requirements.md` lists its IDs, and that spec adds the rows here as it is implemented.

| Spec | Requirement groups |
|---|---|
| 02 dataset-ingestion | FR-DATA-001..007, FR-EVT-001 (dataset path), SEC-UPLOAD-001 |
| 04 cost-policy-engine | FR-COST-001..008, FR-POL-001..007, FR-MIG-001..003, NFR-TEST-001 |
| 03 features-forecasting | FR-FEAT-001..005, FR-FCST-001..007, FR-UNC-001..003, SEC-ART-001 |
| 05 recommendation-workflow | FR-REC-001..007, FR-MIG-004 |
| 06 auth-rbac-console | FR-AUTH-001..005, FR-AUD-*, FR-UI-001..006, FR-OBJ-004..005, SEC-AUTHZ/CSRF/RATE/XSS |
| 07 aws-readonly-events | FR-OBJ-001..003, FR-OBJ-006, FR-EVT-001..009, SEC-IAM-001 |
| 08 controlled-execution-restore | FR-EXEC-001..008, FR-RST-001..003, FR-POL-006 |
| 09 digital-twin-research-lab | FR-TWIN-001..003, FR-LAB-001..004, RES-001..002 |
| 10 experiments-ablation | RES-003..011 |
| 11 security-qa-hardening | NFR-PERF-*, NFR-USE-001, SEC-* (review) |
| 12 deployment-operations | SEC-TLS-001, SEC-S3-001, NFR-OBS-001, NFR-COST-001, FR-OPS (deployed) |
