# Project Memory

The current project state. Permanent decisions live in `docs/DECISIONS.md`. Progress is tracked in `TASKS.md`.

## Current status (2026-12-12)

- **Phase 1 (specifications): complete.** The quality gate passed (see below).
- **Spec 01 (project foundation): complete and verified locally** on branch `feature/01-project-foundation`.
- **Next spec:** `02-dataset-ingestion`, to be written and then implemented with synthetic fixtures.

## Phase 1 quality gate (2026-12-12)

| Check | Result | Evidence |
|---|---|---|
| Every abstract and Review-0 objective maps to SRS requirements | Pass | `docs/TRACEABILITY.md` §1 (7 abstract + 7 Review-0 objectives) |
| Every mandatory requirement has an ID | Pass | 143 requirement rows in `docs/SRS.md`, no duplicate IDs (scripted check) |
| Every requirement has a verification method | Pass | Scripted check: all rows have T/D/I/A. One malformed cell (NFR-MAIN-001) was found and fixed. |
| All cross-document requirement references resolve | Pass | Scripted check over TRACEABILITY, PRD, ARCHITECTURE, SECURITY, RESEARCH_PLAN and spec 01: 0 unknown IDs |
| Architecture matches the approved stack | Pass | ARCHITECTURE §1–2, ADR-001..011 |
| Research and live data modes separated | Pass | SRS §2.4, ADR-011, `Provenance` enum in code |
| Dataset licensing risks documented | Pass | DATASET_CATALOG, ADR-007, FR-DATA-007 |
| Security and AWS cost controls documented | Pass | SECURITY (threat model), AWS_SETUP (approval gate, inventory, cleanup) |
| All seven capabilities represented | Pass | PRD §5, TRACEABILITY §2 |
| Plan has dependencies and measurable acceptance criteria | Pass | TASKS milestones; spec 01 EARS criteria |
| No fabricated research claims | Pass | Secondary paper marked as not read; all prices deferred to verified sources; novelty not claimed |

## Spec 01 verification evidence (2026-12-12, Windows 11 host, Docker 29.6.2, Python 3.12.4)

| Acceptance criterion (directive §8) | Result | Evidence |
|---|---|---|
| 1. Compose starts db, API and worker | Pass | `docker compose up --build -d`: db healthy, migrate exited 0, api healthy, worker running |
| 2. No AWS credentials in local mode | Pass | `.env` has none; the stack runs; no AWS SDK is installed |
| 3. Migrations execute | Pass | migrate log: `Running upgrade -> 0001_foundation` |
| 4. Downgrade and re-upgrade on a disposable DB | Pass | `test_upgrade_downgrade_upgrade_round_trip` on `archivaliq_test` (schema snapshot identical); ORM and migration diff is empty |
| 5. Liveness returns 200 | Pass | curl `/api/v1/health/live` → 200 |
| 6. Readiness reports real DB and worker status | Pass | curl → 200 with DB latency, revision `0001_foundation`, worker heartbeat age |
| 7. Readiness reports unavailable dependencies | Pass | Live stack: worker stopped → 503 `worker=missing`; DB stopped → 503 `database=unavailable`, others `unknown`; both recovered to 200. Integration tests cover stale, missing and pending-migration cases. |
| 8. Heartbeat persisted and monitored | Pass | `worker_heartbeats` upserts using DB time; `worker.started`/`worker.stopped` audit rows observed after container stop and start |
| 9. System Health shows API data | Pass | E2E `test_ready_state_shows_real_values`; screenshots reviewed (light, dark, 375 px) |
| 10. Loading, error and success states | Pass | E2E: ready, real DB outage (second API process), simulated network abort plus Retry |
| 11. HTML/CSS/vanilla JS only | Pass | No frameworks; E2E asserts no external requests and no console or CSP errors |
| 12. Security headers present | Pass | Unit tests plus curl on the live stack |
| 13. Unsafe live-mode startup blocked | Pass | `docker compose run worker` with `OPERATING_MODE=live CLOUD_MUTATIONS_ENABLED=true` exits with code 2 and names the missing settings; no password in the output |
| 14. Ruff and security checks pass | Pass | `ruff check` clean, `ruff format --check` clean, bandit 0 issues, pip-audit no known vulnerabilities |
| 15. Unit and integration tests pass | Pass | Part of the 93 passed |
| 16. Playwright E2E passes | Pass | 9 E2E tests (Chromium 160 headless shell) |
| 17. README instructions accurate | Pass | The commands used during verification match the README |
| 18. No secrets or datasets committed | Pass | Pre-commit check: staged-file review plus a regex secret scan; `.env` is git-ignored |
| 19. TASKS and MEMORY updated | Pass | This file and `TASKS.md` |
| 20. Local commit created | Pass | See `git log` on `feature/01-project-foundation` |

Test totals: **93 passed** (58 unit, 26 integration, 9 E2E), 0 failed, 0 skipped. `backend/app` coverage is 93% (branch coverage enabled).

`app/worker/__main__.py` shows 0% line coverage because it runs only in subprocesses (E2E and Docker), which the coverage tool does not measure. It was verified functionally.

## Known issues and limitations

- Unhandled-exception (500) responses come from Starlette's outermost error middleware. They lack the security headers and the request ID. Hardening is scheduled in spec 06 (SECURITY T13).
- The pytest-playwright `base_url` fixture emits a third-party deprecation warning. Starlette's TestClient warns that `httpx` usage is deprecated in favour of `httpx2`. Neither affects results. Re-evaluate when upgrading pins.
- The `gitleaks` scan runs in CI only; it is not installed locally. Locally, a regex scan of the staged files was used instead.
- Inter is not vendored, so the system font is used unless Inter is installed (DESIGN §3).
- The PostgreSQL container uses the `postgres:16-alpine` tag (16.16 at verification time). Pin to a digest before deployment (spec 12).

## Open dependencies

OD-1 (secondary paper), OD-2 (Dropbox permission: draft email not sent), OD-3 (manual IBM COS trace check: IOTTA blocks automated access), OD-4 (AWS account and budget), OD-5 (deadlines and team roles), OD-6 (Terraform). Details are in `TASKS.md`.

## Environment notes

- Python virtual environment: `.venv` (3.12.4). Playwright Chromium is installed in the user cache (`%LOCALAPPDATA%\ms-playwright`).
- Local DB host port is 55432. The disposable test DB is `archivaliq_test`, created with `createdb` inside the `db` container.
- The repository path contains spaces. `alembic.ini` uses `path_separator = os` for this reason.
