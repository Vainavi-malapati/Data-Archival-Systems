# Architecture

Requirement IDs refer to `docs/SRS.md`. Decisions are recorded in `docs/adr/`.

## 1. Style

ArchivalIQ is a **modular monolith with a separate worker process** (ADR-001). The API and the worker are two entry points of the same codebase and share the database. There are no microservices.

```
 Browser: HTML5 + CSS3 + vanilla JS ES modules (vendored Chart.js, Lucide)
   │  fetch()  same-origin  /api/v1/*
   ▼
 ┌──────────────────────── FastAPI process ────────────────────────┐
 │ Middleware: request ID · security headers · (spec 06) session    │
 │ API routers /api/v1  ── Pydantic schemas (validation, envelopes) │
 │ AuthN provider interface: LocalProvider | CognitoProvider        │
 │ AuthZ dependency: require_role(ADMIN | VIEWER)                   │
 │ Application services (use cases)                                 │
 │   │                 │                           │                │
 │ Repositories     archival_core (pure)       aws_adapter (ports)  │
 │ (SQLAlchemy)     features · forecasting     S3Port, EventPort    │
 │   │              uncertainty · cost         ├ FakeS3Adapter      │
 │   │              policy · optimizer         └ Boto3S3Adapter     │
 │   │              migration · explain                             │
 └───┼──────────────────────────────────────────────────────────────┘
     ▼
 PostgreSQL 16 ◄──────────── Worker process ───────────────┐
  (Alembic)                  heartbeat · job queue (SKIP    │
                             LOCKED) · SQS consumer (live)  │
                             reconciliation · experiments   │
                                   │                        │
                             research/ simulator, digital twin, baselines
                             (calls the same archival_core)
```

## 2. Layers and responsibilities

| # | Layer | Location | Responsibility | Must not |
|---|---|---|---|---|
| 1 | Presentation | `frontend/` | Static pages; `js/api/client.js` is the only module that calls `fetch`; components render with DOM APIs. | Contain business rules or compute costs. |
| 2 | REST API | `backend/app/api/` | HTTP routing, validation, error envelope, status codes. | Access the database directly. |
| 3 | Auth | `backend/app/auth/` (spec 06) | Provider interface, sessions, CSRF, role checks. | Trust client-side role claims. |
| 4 | Application services | `backend/app/services/` | Orchestrate use cases and transactions; call the core, repositories and adapters. | Contain cost or policy formulas. |
| 5 | Repositories | `backend/app/repositories/` | SQLAlchemy queries, pagination, filtering. | Contain business decisions. |
| 6 | Archival core | `archival_core/` | Features, forecasting interface, uncertainty, cost, policy, optimizer, migration control, explanations. | Import FastAPI, SQLAlchemy, Boto3 or perform I/O (NFR-MAIN-001). |
| 7 | ML pipeline | `ml/` | Training, evaluation, registry with checksum verification. | Load untrusted artifacts. |
| 8 | Research | `research/` | Dataset adapters, synthetic generator, simulator, baselines, experiment runner, figures. | Duplicate decision logic (C-7). |
| 9 | AWS integration | `aws_adapter/` | Boto3 calls behind ports; a fake adapter for local and tests. | Be called from `archival_core`. |
| 10 | Workers | `backend/app/worker/` | Heartbeat, job execution, event consumption, schedules. | Approve operations. |
| 11 | Monitoring and audit | `backend/app/observability/`, `audit_logs` table | Structured logs, request IDs, audit trail, health. | Log secrets. |

## 3. Decision pipeline

The pipeline is implemented in `archival_core`, specs 04–05:

```
ObjectState + AccessHistory(resolution-aware)
   → FeatureSnapshot(t)                       FR-FEAT-001..004
   → Forecast{p7, p30, E[N30], uncertainty}   FR-FCST, FR-UNC
   → Candidates = {current} ∪ approved classes
   → for each candidate j: CostBreakdown(j, H, pricing_version)   FR-COST
   → PolicyShield.evaluate(object, j, context) → per-validator results  FR-POL
   → AntiThrashing (cooldown, Δ savings abs/rel, hysteresis)       FR-MIG
   → Adaptive safety (uncertainty, missing metadata, stale pricing) FR-REC-007
   → Decision ∈ {KEEP, DEFER, TRANSITION, BLOCKED} + reason codes
   → Explanation + DecisionReceipt (immutable)                      FR-REC-004/005
```

The objective for candidate class *j* over horizon *H* is:

```
J(j) = E[C_storage(j)] + E[C_requests(j)] + E[C_retrieval(j)] + C_transition(cur→j)
     + C_early_exit(cur, time_in_cur) + E[C_restore(j)] + C_beyond_H(j) + λ·E[delay(j)]
```

The decision is `j* = argmin J(j)` over the feasible set. A transition is proposed only if `J(cur) − J(j*)` exceeds both the absolute and relative thresholds plus the hysteresis margin.

## 4. Data provenance and dataset adapters

Every dataset, object, event and experiment row carries `provenance ∈ {SAMPLE, SYNTHETIC, HISTORICAL, LIVE_AWS}` (FR-DATA-006). Dataset adapters (FR-DATA-001) map sources into a shared `AccessSeries` representation that records `resolution` (for example `EVENT`, `DAY`, `WEEK`):

| Adapter | Source | Resolution | Notes |
|---|---|---|---|
| `WeeklyAggregateAdapter` | Dropbox namespace traces | `WEEK` | Namespace treated as object (documented assumption); no timestamps are synthesised. |
| `EventTraceAdapter` | IBM COS traces, CloudTrail events | `EVENT` | Daily, weekly and monthly windows are derivable. |
| `SyntheticWorkloadAdapter` | Seeded generator | Configurable | Always labelled `SYNTHETIC`. |

Feature extractors read the resolution and compute only the features it supports. Unsupported features are listed in the snapshot's `unavailable_features`.

## 5. Background processing

ADR-003:

- **Local and research mode:** the `jobs` table is claimed with `SELECT … FOR UPDATE SKIP LOCKED`. Jobs carry status, attempts, `run_after` backoff, `locked_by`/`locked_at`, `cancel_requested` and `idempotency_key`.
- **Live mode:** CloudTrail S3 data events → EventBridge rule → SQS queue (with DLQ) → worker consumer → `access_events` (unique on the source event ID) → change detection → re-evaluation job.
- **Heartbeat:** each worker upserts `worker_heartbeats` every `WORKER_HEARTBEAT_INTERVAL_SECONDS`. Readiness reports the worker as stale after `WORKER_STALE_AFTER_SECONDS`.

## 6. Authentication

ADR-004. The `AuthProvider` interface has two implementations:

- `LocalAuthProvider`: Argon2id hashes, opaque server-side session IDs in `HttpOnly; Secure; SameSite=Strict` cookies, and a CSRF token for mutations.
- `CognitoAuthProvider`: Hosted UI, authorization code with PKCE, and server-side token exchange. JWTs are validated against the pool JWKS and the session is kept server-side.

Role membership is stored in the database. Cognito groups map to roles at login.

## 7. Deployment topology (target)

Single EC2 instance running Docker Compose. Services:

- reverse proxy with TLS;
- `api`;
- `worker`;
- `db` (PostgreSQL with scheduled backups to S3), or RDS if approved later.

CloudWatch agent collects logs and metrics. Terraform manages the infrastructure. See `docs/DEPLOYMENT.md`, which also lists the limitations of a single server.

## 8. Repository layout

```
.kiro/{steering,specs}/   docs/ (+ adr/)   frontend/   backend/{app,alembic}/
archival_core/   ml/   research/   aws_adapter/   configs/   data/
infrastructure/{docker,terraform}/   scripts/   tests/{unit,integration,e2e,live}/
.github/workflows/
```

Directories are created only when the first real module lands in them. No placeholder files are added.

## 9. Implementation order

The order was revised and approved in Phase 0 (ADR-009). The deterministic cost and policy engine (spec 04) is built before forecasting (spec 03). It can be fully tested without a model, and forecasting then plugs into a verified decision pipeline.

`01 foundation → 02 dataset ingestion → 04 cost & policy → 03 features & forecasting → 05 recommendations → 06 auth & console → 07 AWS read-only & events → 08 execution & restore → 09 twin & lab → 10 experiments → 11 hardening → 12 deployment`
