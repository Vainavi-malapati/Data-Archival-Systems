# Software Requirements Specification: ArchivalIQ

| Field | Value |
|---|---|
| Product | ArchivalIQ |
| Academic title | Adaptive Data Archival for Event-Driven Cloud Object Storage Using Access-Pattern Forecasting and Cost-Aware Policies |
| Document status | Baseline v1.0 (Phase 1) |
| Structure | Adapted from ISO/IEC/IEEE 29148 |
| Owner | Batch A11-1, Mohan Babu University |

This document is the **single source of truth for requirement identifiers**. Other documents reference these IDs instead of restating requirements. `docs/TRACEABILITY.md` maps every ID to its specification, implementation and tests.

## 1. Introduction

### 1.1 Purpose

The SRS defines the functional, non-functional, security and research requirements for the complete ArchivalIQ product: a policy-governed archival recommendation and management system for Amazon S3, plus a reproducible research framework that evaluates it.

### 1.2 Scope

ArchivalIQ:

- monitors object metadata and access events;
- forecasts future access with an uncertainty assessment;
- compares the expected total cost of each eligible storage class;
- enforces administrator policies independently of machine learning;
- generates explainable recommendations with decision receipts;
- executes approved transitions and restores on allowlisted resources;
- replays historical workloads in a digital twin for research and what-if analysis.

Out of scope: multi-cloud providers, automatic object deletion, cross-region replication management, mobile applications, and external AI/LLM services.

### 1.3 Definitions

| Term | Definition |
|---|---|
| Object | An S3 object version, or a dataset entity treated as an object under a documented modelling assumption. |
| Storage class | An S3 storage class. Initial set: `STANDARD`, `STANDARD_IA`, `GLACIER` (S3 Glacier Flexible Retrieval). |
| Horizon *H* | The evaluation period over which expected costs are compared. |
| Recommendation | The persisted outcome of evaluating one object: `KEEP`, `DEFER`, `TRANSITION` or `BLOCKED`. |
| Decision receipt | An immutable record of every input, candidate, cost and policy result behind a recommendation (FR-REC-004). |
| Policy shield | The deterministic policy engine whose results machine learning cannot override. |
| Shadow mode | Live observation and recommendation without executing any cloud mutation. |
| Data provenance | One of `SAMPLE`, `SYNTHETIC`, `HISTORICAL`, `LIVE_AWS`. |
| Operating mode | One of `local`, `research`, `live` (Section 2.4). |

### 1.4 References

- R1. Motta, F.A.A. et al. (2026). A multiclass cost–latency aware framework for multi-tiered cloud storage optimization via access pattern forecasting. *Computer Communications* 249, 108437. doi:10.1016/j.comcom.2026.108437. (Read.)
- R2. Chen, J. et al. (2026). Uncertainty-aware online time series multi-step forecasting framework in cloud systems. *IEEE TKDE* 38(5), 3277–3290. doi:10.1109/TKDE.2026.3674583. **Not yet obtained (open dependency OD-1).**
- R3. Capstone project abstract and Review-0 presentation, Batch A11-1 (2026–2027).
- R4. *Vibe Coding: A Complete Beginner-to-Production Guide* (development method).
- R5. Official AWS documentation and pricing pages. Each price is recorded with its URL and retrieval date in the versioned pricing configuration.

## 2. Overall description

### 2.1 Product perspective

ArchivalIQ is a modular monolith: a FastAPI API, a separate background worker, PostgreSQL, a static HTML/CSS/JavaScript console, a shared domain package (`archival_core`) and an AWS adapter. See `docs/ARCHITECTURE.md`.

### 2.2 User roles

| Role | Description | Permissions |
|---|---|---|
| Administrator | Storage or cloud administrator responsible for cost and compliance. | Everything a viewer can do, plus: manage policies, pricing, connections and users; approve or reject recommendations; trigger execution and restores; run experiments. |
| Viewer (analyst) | Analyst, auditor, researcher or examiner. | Read dashboards, objects, recommendations, experiments and audit logs; export results. No mutations. |
| System (worker) | Non-human principal. | Process events and jobs; create recommendations; never approve its own proposed cloud mutations. |

### 2.3 Operating environment

- Server: Python 3.12, PostgreSQL 16, Docker. Initially a single EC2 host running Docker Compose.
- Client: current Chrome, Edge and Firefox at viewport widths of 375 px, 768 px and 1440 px.
- AWS region: `ap-south-1` (provisional and configurable).

### 2.4 Operating modes

| Mode | Data provenance allowed | AWS access | Cloud mutations |
|---|---|---|---|
| `local` | `SAMPLE`, `SYNTHETIC` | None (fake adapter) | Never |
| `research` | `SAMPLE`, `SYNTHETIC`, `HISTORICAL` | None | Never |
| `live` | All, including `LIVE_AWS` | Read on allowlisted buckets | Only when `CLOUD_MUTATIONS_ENABLED=true` **and** an administrator has approved the individual operation |

### 2.5 Constraints

- C-1: Frontend uses only HTML5, CSS3 and vanilla JavaScript ES modules, with vendored Chart.js and Lucide. No frontend frameworks, TypeScript or Tailwind.
- C-2: Backend uses Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic and PostgreSQL.
- C-3: ML uses Pandas, NumPy, PyArrow, scikit-learn, XGBoost (where justified), Matplotlib and SHAP (optional).
- C-4: No paid services, external AI APIs or new infrastructure without documented approval.
- C-5: No billable AWS resource is created without explicit user approval.
- C-6: Third-party data or code without a licence is not redistributed or copied (ADR-007).
- C-7: The same `archival_core` decision code serves both the simulator and the live system (ADR-002).

### 2.6 Assumptions and dependencies

- OD-1: The secondary paper R2 is unavailable. The uncertainty design (FR-UNC-*) stays provisional until it is reviewed.
- OD-2: The Dropbox trace licence is unresolved (`docs/DATASET_CATALOG.md`). Historical experiments on it are blocked until permission or another legal basis is established.
- OD-3: IBM COS trace details could not be verified programmatically because SNIA IOTTA serves a browser challenge. Manual verification is required.
- OD-4: The AWS account type and budget will be confirmed before any cloud resource is created.

## 3. Functional requirements

Priority uses MoSCoW: **M** = must, **S** = should, **C** = could. Verification methods: **T** = automated test, **D** = demonstration, **I** = inspection, **A** = analysis or experiment.

### 3.1 Platform and operations (OPS)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-OPS-001 | The system shall start locally with one documented command and no AWS credentials. | M | T, D |
| FR-OPS-002 | The system shall expose a liveness endpoint that does not depend on external services. | M | T |
| FR-OPS-003 | The system shall expose a readiness endpoint reporting the database, the migration revision and the worker heartbeat. It shall return HTTP 503 when a required dependency is unavailable. | M | T |
| FR-OPS-004 | The worker shall persist a heartbeat at a configurable interval. A heartbeat older than the configured threshold shall be reported as stale. | M | T |
| FR-OPS-005 | The system shall show the operating mode, data provenance and cloud-mutation state on every console page. | M | T, I |
| FR-OPS-006 | The system shall validate configuration at startup and refuse unsafe combinations (SEC-CFG-*). | M | T |
| FR-OPS-007 | The system shall provide a PostgreSQL-backed job queue with claim, complete, fail, retry with backoff and cooperative cancellation. | M | T |
| FR-OPS-008 | The system shall emit structured JSON logs carrying a request correlation ID. | M | T |
| FR-OPS-009 | The System Health page shall display API-derived health information with loading, error and success states. | M | T |

### 3.2 Authentication and authorization (AUTH)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-AUTH-001 | The system shall authenticate users through a provider interface with two implementations: local (Argon2 password hashing, server-side sessions) and Amazon Cognito (OIDC authorization code with PKCE). | M | T |
| FR-AUTH-002 | The backend shall enforce the administrator and viewer roles on every protected endpoint. | M | T |
| FR-AUTH-003 | Local development accounts shall be visibly labelled and refused when `APP_ENV` is `staging` or `production`. | M | T |
| FR-AUTH-004 | The system shall support logout, session expiry and session invalidation when a role changes. | M | T |
| FR-AUTH-005 | Administrators shall manage user roles. Every role change shall be audited. | S | T |

### 3.3 Cloud connection and object metadata (OBJ)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-OBJ-001 | The system shall discover buckets on the configured allowlist only. | M | T |
| FR-OBJ-002 | The system shall synchronise object metadata (key, version ID, size, ETag, storage class, last-modified time, encryption, Object Lock and legal-hold status where readable) using paginated listing. | M | T |
| FR-OBJ-003 | The system shall support versioned buckets and record object versions separately. | M | T |
| FR-OBJ-004 | The storage explorer shall paginate, filter (bucket, prefix, class, provenance, size, age) and sort objects on the server. | M | T |
| FR-OBJ-005 | The object details page shall show metadata, access history, feature snapshot, forecasts, recommendations and audit history for one object. | M | T |
| FR-OBJ-006 | The system shall reconcile stored metadata with S3 on a schedule and flag drift. | M | T |

### 3.4 Access events and event-driven adaptation (EVT)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-EVT-001 | The system shall ingest object-level access events from CloudTrail S3 data events delivered through EventBridge and SQS in live mode, and from dataset adapters in research mode. | M | T |
| FR-EVT-002 | The system shall validate event schemas and reject malformed events with a recorded reason. | M | T |
| FR-EVT-003 | The system shall deduplicate events using the source event ID, enforced by a database unique constraint. | M | T |
| FR-EVT-004 | The system shall accept delayed and out-of-order events, recording both event time and ingestion time. | M | T |
| FR-EVT-005 | The system shall retry transient failures with bounded exponential backoff and route permanent failures to a dead-letter queue. | M | T |
| FR-EVT-006 | The system shall detect significant access-behaviour changes (for example, an access to an object in an archival class, or a rate shift beyond a threshold) and enqueue rate-limited re-evaluation. | M | T, A |
| FR-EVT-007 | The system shall run scheduled inactivity evaluation and reconciliation in addition to event-triggered evaluation. | M | T |
| FR-EVT-008 | The system shall measure event-delivery delay (event time to ingestion) separately from recommendation computation latency. | M | T, A |
| FR-EVT-009 | The event monitor page shall show recent events, processing outcomes, the DLQ count and queue lag. | M | T |

### 3.5 Feature engineering (FEAT)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-FEAT-001 | The system shall compute features using only information available at the prediction time *t* (point-in-time correctness). | M | T |
| FR-FEAT-002 | For timestamped sources, features shall include object age, time since last access, access counts over 1/7/30/90 days, mean and standard deviation of inter-access intervals, trend, burstiness, size, current class, time in current class, previous migration count and periodicity indicators. | M | T |
| FR-FEAT-003 | For weekly aggregate sources, features shall use windows that are whole multiples of the source resolution (for example 1, 4 and 13 weeks). Daily or hourly timestamps shall not be synthesised. | M | T, I |
| FR-FEAT-004 | Every feature snapshot shall record its feature schema version, source resolution and the names of any unavailable features. Missing values shall be represented explicitly, not imputed silently. | M | T |
| FR-FEAT-005 | Target labels (access within 7 days, access within 30 days, access count within 30 days) shall be derived from observations after *t* only, with source-resolution equivalents documented. | M | T |

### 3.6 Forecasting (FCST)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-FCST-001 | The system shall provide these forecasters behind one interface: recency heuristic, moving average, logistic regression, random forest, XGBoost and an access-count regressor. | M | T |
| FR-FCST-002 | Training shall use chronological splits with a gap of at least the target horizon between train, validation and test periods. | M | T |
| FR-FCST-003 | Preprocessing (including SMOTE for the base-paper reproduction) shall be fitted on training folds only. | M | T |
| FR-FCST-004 | Model selection shall use validation metrics and decision-level cost on validation data, never test data. | M | T, A |
| FR-FCST-005 | Model artifacts shall be stored with version, training dataset ID, feature schema, hyperparameters, seed, validation metrics, training timestamp, source-code commit and SHA-256 checksum. | M | T |
| FR-FCST-006 | The system shall load model artifacts only from its own registry after checksum verification. | M | T |
| FR-FCST-007 | The access intelligence page shall show forecasts, model status and calibration for the deployed model. | M | T |

### 3.7 Uncertainty assessment (UNC). Provisional pending OD-1

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-UNC-001 | Access probabilities used in decisions shall be calibrated on held-out validation data, and calibration error shall be reported. | M | T, A |
| FR-UNC-002 | Each forecast shall carry an uncertainty assessment derived from measured quantities (for example ensemble dispersion, prediction intervals or history sufficiency). Values without a defined computation shall not be presented as confidence. | M | T, I |
| FR-UNC-003 | When history is insufficient or uncertainty exceeds the policy threshold, the decision engine shall return `DEFER` or `KEEP` with a reason code. | M | T |

### 3.8 Cost model (COST)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-COST-001 | Pricing shall be versioned and region-specific. Each version shall record region, currency, effective date, source URL and retrieval date. | M | T, I |
| FR-COST-002 | The cost model shall support `STANDARD`, `STANDARD_IA` and `GLACIER` initially. Other classes shall be added only after their pricing and behaviour are verified. | M | T |
| FR-COST-003 | Expected cost over horizon *H* shall include storage, requests, retrieval, transition, restore, minimum billable object size, minimum storage duration, early-exit (pro-rated early-deletion) charges, archival metadata overhead, data transfer and monitoring charges where applicable. | M | T |
| FR-COST-004 | The objective shall be expected monetary cost plus a configurable latency or retrieval-delay penalty λ. | M | T |
| FR-COST-005 | Cost calculation shall account for commitments that extend beyond *H* (for example the remaining minimum duration after a transition). | M | T |
| FR-COST-006 | Every cost result shall include a per-component breakdown. | M | T |
| FR-COST-007 | The cost simulator page shall let a user evaluate keeping versus moving any object to each candidate class, showing components, retrieval implications, uncertainty and policy restrictions, without changing any data. | M | T |
| FR-COST-008 | Each recommendation shall be marked as using stale pricing when its pricing version is older than a configured age. Stale pricing triggers adaptive safety behaviour (FR-REC-007). | S | T |

### 3.9 Policy shield (POL)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-POL-001 | The policy engine shall be deterministic and independent of ML. No prediction can override a mandatory policy. | M | T, I |
| FR-POL-002 | Validators shall cover retention, legal hold, protected objects, retrieval-delay limits, minimum storage duration, migration cooldown, minimum expected savings, prediction uncertainty, administrator permissions and approved storage classes. | M | T |
| FR-POL-003 | Application-level holds shall be distinguished from native S3 Object Lock retention and legal hold. | M | T, I |
| FR-POL-004 | Missing or ambiguous policy information shall result in rejection (fail closed). | M | T |
| FR-POL-005 | Policies shall be versioned. Every evaluation shall store the policy version, the result of each validator and a human-readable blocking reason. | M | T |
| FR-POL-006 | Policies shall be revalidated immediately before execution. | M | T |
| FR-POL-007 | Administrators shall create, edit, version, assign (by bucket or prefix) and retire policies through the policy management page. | M | T |

### 3.10 Recommendations and anti-thrashing (REC, MIG)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-REC-001 | For each eligible object the engine shall execute steps 1–13 of master directive §17, in order. | M | T |
| FR-REC-002 | The current storage class shall always be a candidate. Outcomes shall be `KEEP`, `DEFER`, `TRANSITION` or `BLOCKED`. The engine shall not force a transition. | M | T |
| FR-REC-003 | Each recommendation shall contain every field listed in master directive §17, including the model, pricing and policy versions and the expiration time. | M | T |
| FR-REC-004 | Each recommendation shall have an immutable decision receipt containing object state, forecast, candidates, cost breakdowns, policy evaluations, rejected alternatives with reasons, the selected action, versions and the decision timestamp. Re-running the receipt inputs through the same versions shall reproduce the decision. | M | T |
| FR-REC-005 | Each recommendation shall have a human-readable explanation generated from reason codes and cost components. | M | T |
| FR-REC-006 | The recommendations page shall filter by outcome, status, bucket and savings, and administrators shall approve or reject from it. | M | T |
| FR-REC-007 | Adaptive safety: uncertainty above threshold, missing metadata, stale pricing or an unexpected access to an object since forecast time shall each produce `DEFER` or `KEEP` with a specific reason code. | M | T |
| FR-MIG-001 | The anti-thrashing controller shall enforce a per-object cooldown after a transition. | M | T |
| FR-MIG-002 | A transition shall require expected savings above both an absolute and a relative threshold, net of early-exit and transition costs. | M | T |
| FR-MIG-003 | A configurable hysteresis margin shall prevent oscillation between classes with near-equal cost. | M | T |
| FR-MIG-004 | The system shall count repeated migrations (A→B→A within a window) as a monitored metric. | M | T |

### 3.11 Approval, execution, restore and verification (EXEC, RST)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-EXEC-001 | Storage-class mutations shall require administrator approval of the specific recommendation and `CLOUD_MUTATIONS_ENABLED=true` in live mode. | M | T |
| FR-EXEC-002 | Dry-run execution shall be available in every mode and shall report the exact AWS calls that would be made. | M | T |
| FR-EXEC-003 | Before execution the system shall re-read current object state (ETag, version, class, lock status) and abort if it differs from the recommendation snapshot. | M | T |
| FR-EXEC-004 | Operations shall be idempotent, using an idempotency key per approved operation. | M | T |
| FR-EXEC-005 | The system shall account for versioning, encryption settings, the 5 GB single-copy limit (multipart copy beyond it) and archived-object restore prerequisites. | M | T |
| FR-EXEC-006 | After an operation the system shall verify the resulting storage class, size and checksum or ETag semantics, and record the outcome. | M | T |
| FR-EXEC-007 | The system shall never delete original objects or prior versions automatically. | M | T, I |
| FR-EXEC-008 | Shadow mode shall generate and track recommendations in live mode with all mutations disabled, and later compare them with observed access. | M | T, A |
| FR-RST-001 | Administrators shall request restores of archived objects with tier and duration. | M | T |
| FR-RST-002 | The system shall monitor restore status until completion or expiry. | M | T |
| FR-RST-003 | The restore center shall list restore requests, their status and their estimated cost. | M | T |

### 3.12 Audit (AUD)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-AUD-001 | All security-relevant and state-changing actions (login, role change, policy change, approval, rejection, execution, restore, configuration-relevant startup) shall be written to an append-only audit log with actor, action, target, outcome, request ID and UTC timestamp. | M | T |
| FR-AUD-002 | The audit log page shall filter and paginate. Application roles shall not be able to modify or delete audit entries. | M | T |

### 3.13 Dashboard and console (UI)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-UI-001 | The console shall provide the 17 pages listed in master directive §10. Each page shall be added to navigation only when it is functional. | M | T, I |
| FR-UI-002 | The overview dashboard shall show only backend-derived values for every item listed in master directive §10. Realized savings shall be shown only when measured. | M | T |
| FR-UI-003 | Every page shall implement loading, empty, error and success states. | M | T |
| FR-UI-004 | Every visible control shall perform its function. Decorative non-functional controls are prohibited. | M | T, I |
| FR-UI-005 | The console shall support light and dark themes, responsive layouts and keyboard navigation, and shall target WCAG 2.2 AA. | M | T |
| FR-UI-006 | Data provenance shall be labelled wherever data is displayed. Sample or simulated data shall never be presented as live. | M | T, I |

### 3.14 Data management (DATA)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-DATA-001 | Separate dataset adapters shall exist for weekly aggregate traces, timestamped object-level events and synthetic workloads, mapping to a shared domain representation that keeps source-resolution metadata. | M | T |
| FR-DATA-002 | Acquisition scripts shall download third-party data to `data/raw/` and record SHA-256 checksums, size and download date. Raw files shall be treated as immutable. | M | T |
| FR-DATA-003 | Each dataset shall have a manifest with source, licence, download date, checksums, schema, record count, time range, preprocessing steps, missing fields and synthetic assumptions. | M | T, I |
| FR-DATA-004 | Validation utilities shall check schema, types, ranges, duplicates and temporal continuity, and produce a quality report. | M | T |
| FR-DATA-005 | The synthetic generator shall be seeded and configuration-driven, and shall produce the nine behaviours in master directive §12. | M | T |
| FR-DATA-006 | Data provenance shall be stored on every dataset, object, event and experiment row and returned in API responses. | M | T |
| FR-DATA-007 | Historical datasets with unresolved licensing shall be blocked from import unless an administrator records a permission reference. | M | T |

### 3.15 Digital twin and research laboratory (TWIN, LAB)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| FR-TWIN-001 | The digital twin shall replay historical or synthetic workloads using only metadata, through the same `archival_core` decision pipeline as live mode. | M | T, I |
| FR-TWIN-002 | What-if simulation shall evaluate proposed changes (retention, retrieval SLA, pricing, savings threshold, cooldown) and show their effect on recommendations and costs before the change is applied. | M | T |
| FR-TWIN-003 | Simulations shall never call mutating AWS APIs. | M | T, I |
| FR-LAB-001 | Authorised users shall import datasets, view metadata and quality, and configure models, baselines, pricing, policies and seeds. | M | T |
| FR-LAB-002 | Experiments shall run as background jobs with progress reporting and safe cancellation. | M | T |
| FR-LAB-003 | Experiment configurations and actual results shall be persisted. | M | T |
| FR-LAB-004 | Users shall compare strategies and export metrics as CSV and JSON, and figures as PNG and SVG or PDF. | M | T |

## 4. Research requirements (RES)

| ID | Requirement | Pri | Verify |
|---|---|---|---|
| RES-001 | Implement the baselines: All-Standard, fixed age-based lifecycle, fixed inactivity-based lifecycle, frequency threshold, base-paper (R1) reproduction implemented independently from its published method, an Intelligent-Tiering-inspired simulation (clearly labelled), and the proposed framework. | M | T, I |
| RES-002 | All strategies shall be evaluated on equivalent workloads, pricing versions, initial states and horizons. Baselines shall not be weakened. | M | I, A |
| RES-003 | Compute the prediction metrics in master directive §21 with the definitions in `docs/EXPERIMENT_PROTOCOL.md`, handling zero denominators explicitly. | M | T |
| RES-004 | Compute the storage-management metrics in master directive §21. | M | T |
| RES-005 | Run ablations removing forecasting, cost optimisation, policy constraints, event-driven adaptation, migration cooldown and uncertainty-aware decisions. | M | A |
| RES-006 | Run sensitivity analyses over the nine parameters in master directive §21. | M | A |
| RES-007 | Stochastic experiments shall use at least 10 seeds and report 95% bootstrap confidence intervals. | M | A |
| RES-008 | Negative and inconclusive results shall be preserved and reported. | M | I |
| RES-009 | Measured AWS results shall be reported separately from simulated costs. | M | I |
| RES-010 | Figures shall be generated only from persisted experiment outputs, each with a run ID in its caption metadata. | M | T, I |
| RES-011 | Each experiment shall record the code commit, configuration hash, dataset manifest checksum, pricing version and seeds, sufficient for an independent re-run. | M | T |

## 5. Non-functional requirements (NFR)

Numeric targets marked *(provisional)* will be confirmed against measurements in spec 11.

| ID | Requirement | Verify |
|---|---|---|
| NFR-PERF-001 | Paginated list APIs return within 500 ms at p95 for 100,000 objects on the reference host *(provisional)*. | A |
| NFR-PERF-002 | Single-object recommendation computation completes within 200 ms at p95, excluding event delivery *(provisional)*. | A |
| NFR-PERF-003 | The worker processes at least 50 events per second on the reference host *(provisional)*. | A |
| NFR-REL-001 | Event processing is idempotent, and redelivery does not create duplicate state. | T |
| NFR-REL-002 | The worker resumes after a restart without losing claimed jobs: stale locks are reclaimed after a timeout. | T |
| NFR-MAIN-001 | Domain logic in `archival_core` has no dependency on FastAPI, SQLAlchemy or Boto3, enforced by an import-boundary test. | T, I |
| NFR-MAIN-002 | Ruff lint and format checks pass in CI. | T |
| NFR-TEST-001 | Line coverage of at least 80% for `archival_core` cost, policy and decision modules, with explicit critical-path tests. | T |
| NFR-USE-001 | The console meets WCAG 2.2 AA for contrast, focus visibility, labels and keyboard operation. | T, I |
| NFR-USE-002 | Layouts are usable at 375, 768 and 1440 px widths. | T |
| NFR-PORT-001 | The product runs under Docker Compose on Windows, macOS and Linux hosts. | D |
| NFR-OBS-001 | Logs are structured JSON. Health, queue depth and worker lag are observable via the API and CloudWatch in deployment. | T, I |
| NFR-COST-001 | Cloud resources are tagged, budgeted and documented with teardown instructions before creation. | I |

## 6. Security requirements (SEC)

Details and the threat model are in `docs/SECURITY.md`.

| ID | Requirement | Verify |
|---|---|---|
| SEC-CFG-001 | Startup fails if `OPERATING_MODE=live` without `AUTH_PROVIDER=cognito`, the Cognito settings and a non-empty bucket allowlist. | T |
| SEC-CFG-002 | Startup fails if `CLOUD_MUTATIONS_ENABLED=true` outside live mode. | T |
| SEC-CFG-003 | Startup fails in staging or production if dev accounts are allowed, local auth is selected, HTTPS enforcement is off, or static AWS access keys are present in the environment. | T |
| SEC-HDR-001 | Responses include Content-Security-Policy (no inline script), X-Content-Type-Options, Referrer-Policy, X-Frame-Options/frame-ancestors, Permissions-Policy and Cross-Origin-Opener-Policy, plus HSTS when HTTPS is enforced. | T |
| SEC-AUTHZ-001 | Authorisation is enforced server-side. Tests cover every protected route for both roles and for anonymous access. | T |
| SEC-INJ-001 | All database access uses SQLAlchemy parameterised statements. No string-built SQL from user input. | T, I |
| SEC-XSS-001 | The frontend inserts untrusted data with `textContent` or attribute setters only, never `innerHTML` with dynamic data. | T, I |
| SEC-CSRF-001 | Cookie-authenticated state-changing requests require a CSRF token and `SameSite` cookies. | T |
| SEC-RATE-001 | Login and mutation endpoints are rate limited. | T |
| SEC-SECRET-001 | No secrets in the repository. CI runs secret scanning. Logs redact secret-like fields. | T |
| SEC-IAM-001 | IAM policies are least-privilege and scoped to allowlisted bucket ARNs. Mutation permissions are attached only to an execution role. | I |
| SEC-S3-001 | S3 Block Public Access is enabled on every bucket the project creates. | I |
| SEC-TLS-001 | HTTPS is required in staging and production. | D, T |
| SEC-ART-001 | Serialized model artifacts are loaded only after checksum verification against the registry (FR-FCST-006). | T |
| SEC-UPLOAD-001 | Dataset uploads validate type, size and filename, and are stored outside the web root. | T |
| SEC-DEP-001 | Dependencies are pinned. CI runs `pip-audit` and `bandit`. | T |

## 7. Use cases

| ID | Actor | Summary | Main flow | Alternate and error flows |
|---|---|---|---|---|
| UC-01 | Admin, Viewer | Sign in | Enter credentials or use Cognito → session established → overview shown | Invalid credentials give a generic error; rate limit gives 429; a disabled account is refused |
| UC-02 | Admin | Synchronise objects | Choose connection → start sync job → progress → objects listed | Bucket not allowlisted is refused; AWS throttling is retried; partial failure is reported |
| UC-03 | Viewer | Browse objects | Filter and sort → open details | Empty result gives the empty state |
| UC-04 | Admin | Create or edit a policy | Edit form → validate → preview impact (what-if) → save new version | Conflicting rule rejects the save with reasons |
| UC-05 | System | Generate recommendations | Event or schedule → feature snapshot → forecast → costs → policy → decision → receipt | Insufficient history gives `DEFER`; stale pricing gives `DEFER` |
| UC-06 | Admin | Approve or reject a recommendation | Review receipt → approve (or reject with reason) → audit entry | Expired recommendation cannot be approved |
| UC-07 | Admin | Execute an approved transition | Dry run → confirm → revalidate → execute → verify | State drift aborts; mutations disabled stays dry-run only |
| UC-08 | Admin | Restore an archived object | Request tier and days → monitor → completed | Object not archived is refused |
| UC-09 | Admin | Run an experiment | Select dataset, strategies, pricing, policy and seeds → start → monitor → results | Cancel stops safely; failure is recorded with its error |
| UC-10 | Viewer | Export results | Choose run → CSV/JSON/figure | Run incomplete disables export with a stated reason |
| UC-11 | Admin | What-if simulation | Choose change → replay in twin → compare | Dataset too large is refused with the configured limit |
| UC-12 | Admin, Viewer | Check system health | Open System Health → view status | API unreachable shows the error state with retry |

## 8. Input and output requirements

- IO-001: All API inputs are validated with Pydantic models: types, ranges, string lengths and enumerations. Unknown fields are rejected on mutation endpoints.
- IO-002: All API responses are JSON with UTC ISO-8601 timestamps (`Z` suffix). Money is a decimal string plus an ISO-4217 currency code. Sizes are in bytes.
- IO-003: List endpoints use `page`/`page_size` (maximum 200) or cursor pagination, and return `total` where it is computable at reasonable cost.
- IO-004: Each response carrying data includes its `provenance` value.
- IO-005: Exports are UTF-8 CSV with a header row, or JSON. Figures are PNG (300 dpi) and SVG or PDF.

## 9. Error handling

- ERR-001: Errors use one JSON envelope: `{"error": {"code", "message", "request_id", "details"}}`. Messages are safe for users and contain no stack traces or secrets.
- ERR-002: Status codes: 400/422 validation, 401 unauthenticated, 403 forbidden, 404 not found, 409 state conflict, 429 rate limited, 503 dependency unavailable, 500 unexpected (logged with the request ID).
- ERR-003: Background failures are recorded on the job with the attempt count and last error. They are retried when transient and dead-lettered when permanent.
- ERR-004: The frontend shows an error state with a retry control for every failed request, and never presents stale data as current.

## 10. Acceptance criteria

Each requirement is accepted when its verification method passes:

- **T**: the referenced automated test passes in CI.
- **D**: a demonstration is recorded in the phase report.
- **I**: an inspection checklist item is signed off in the phase report.
- **A**: an analysis or experiment result is persisted with its run ID.

Per-slice acceptance criteria live in each `.kiro/specs/*/requirements.md`, and they reference these IDs.

## 11. Traceability

See `docs/TRACEABILITY.md`.
