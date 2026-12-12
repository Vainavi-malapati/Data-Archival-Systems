# Test Plan

## 1. Strategy

| Level | Tool | Location | Needs | Runs in CI |
|---|---|---|---|---|
| Unit | pytest | `tests/unit/` | Nothing external | Yes |
| Integration | pytest, PostgreSQL 16, moto (spec 07+) | `tests/integration/` | `TEST_DATABASE_URL` pointing at a **disposable** database | Yes (service container) |
| End-to-end | pytest-playwright (Chromium) | `tests/e2e/` | PostgreSQL; the tests start their own API and worker processes | Yes |
| Live AWS | pytest, marked `live` | `tests/live/` | Approved AWS resources and credentials | **No.** Run manually after approval only |
| Accessibility and responsive | Playwright (keyboard, viewports, landmark and ARIA assertions) | `tests/e2e/` | As E2E | Yes |

Markers: `unit`, `integration`, `e2e` and `live`. Integration and E2E tests **skip with a visible reason** when `TEST_DATABASE_URL` is unset. They never silently pass. CI always sets the variable.

**Disposable database rule:** test fixtures refuse to run unless the database name in `TEST_DATABASE_URL` ends with `_test`. This prevents a run against a development or production database.

## 2. Mock policy

- AWS calls are replaced by `FakeS3Adapter` or moto. Every test that does so states it in its docstring.
- UI error-state tests may use Playwright's `page.route` to simulate a network failure. These tests are named `*_simulated_*`. Dependency-failure cases are also tested for real, for example an API process started with an unreachable database.
- Hardcoded success responses inside application code are prohibited.

## 3. Coverage

- `archival_core` cost, policy, optimizer and migration modules: **≥ 80% line coverage** (NFR-TEST-001), plus critical-path tests listed in each spec.
- Coverage is reported for `backend/app` but has no gate until spec 06.

## 4. Test inventory by spec

| Spec | Unit | Integration | E2E |
|---|---|---|---|
| 01 Foundation | Config validation; security headers; log redaction; readiness aggregation; heartbeat staleness | Migrations up/down/up; readiness against real DB; DB-down readiness (503); heartbeat persistence; job claim with SKIP LOCKED, retry and stale-lock reclaim | System Health success; API reports DB unavailable (real); network failure (simulated); theme toggle; keyboard reachability; 375/1440 px layout |
| 02 Datasets | Adapters; manifest checksum; validators; synthetic generator determinism | Import job; provenance persistence; licence block | Dataset list |
| 04 Cost & policy | Every cost component and edge case (minimum size, minimum duration, early exit, beyond-*H* commitment, zero accesses, huge objects); every validator; fail-closed paths | Pricing version load | Cost simulator |
| 03 Forecasting | Point-in-time features; label generation; no leakage across split gaps; calibration metrics | Model registry checksum refusal | Access intelligence |
| 05 Recommendations | Selection logic; hysteresis; cooldown; adaptive safety reason codes; receipt reproducibility | Persist and approve flows | Generate, approve, reject |
| 06 Auth & console | Password hashing; session expiry; CSRF | Route-matrix authorisation (admin, viewer, anonymous) | Login, logout, unauthorized access |
| 07 AWS & events | Event parsing; dedup keys; change detection | moto sync and pagination; SQS consumer; DLQ | Object sync (fake adapter) |
| 08 Execution | Idempotency keys; drift detection | Dry run; execution with moto; verification | Dry-run execution |
| 09–10 Twin & experiments | Metrics with zero denominators; baselines | Experiment persistence and cancellation | Run experiment, export results |
| 11 Hardening | Fuzzed inputs | Rate limits; load test | Full regression; accessibility audit |

## 5. Manual checklist per release (from the Vibe Coding guide §27)

Functionality, loading/empty/error states, 375/768/1440 px layouts, keyboard navigation, no secrets in Git, authorisation verified, input validation, lint, tests and Docker build.

## 6. Commands

```powershell
.\.venv\Scripts\python -m pytest -m unit
$env:TEST_DATABASE_URL = "postgresql+psycopg://archivaliq:<password>@127.0.0.1:55432/archivaliq_test"
.\.venv\Scripts\python -m pytest -m "integration or e2e"
.\.venv\Scripts\python -m pytest --cov
```
