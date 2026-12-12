# Implementation Plan: 01 Project Foundation

- [x] 1. Python project configuration
  - Create `pyproject.toml` (project metadata, Ruff, pytest markers, coverage, bandit settings).
  - Create `requirements/runtime.txt`, `requirements/dev.txt` and `requirements/constraints.txt` (pinned).
  - _Requirements: 8.1; SEC-DEP-001_

- [x] 2. Settings and configuration safety
  - Implement `backend/app/config.py` with enums, `SecretStr` database URL and the validation rules.
  - Unit tests covering every rule in Requirement 5.
  - _Requirements: 5.1â€“5.4_

- [x] 3. Observability
  - JSON log formatter with redaction; request-ID context variable and middleware.
  - Unit tests.
  - _Requirements: 6.2, 6.3_

- [x] 4. Database layer and migration `0001_foundation`
  - Models, session factory, Alembic environment and migration with role seed.
  - Integration test: upgrade â†’ downgrade base â†’ upgrade.
  - _Requirements: 2.1â€“2.3_

- [x] 5. Job queue and worker
  - `jobs/queue.py` (enqueue, claim, complete, fail with backoff, reclaim, cancel); worker runner, heartbeat thread, audit entries, signals.
  - Integration tests for Requirement 4.
  - _Requirements: 4.1â€“4.7_

- [x] 6. Health services, APIs and security headers
  - Checks, pure aggregation, `/health/live`, `/health/ready`, `/system/info`; security header middleware; static mount.
  - Unit and integration tests.
  - _Requirements: 3.1â€“3.6, 6.1_

- [x] 7. Frontend foundation
  - Tokens, base, layout and components CSS; API client; shell; theme; vendored Lucide; landing page; System Health page.
  - _Requirements: 7.1â€“7.7_

- [x] 8. Containers
  - Dockerfile (non-root), `.dockerignore`, `docker-compose.yml` (db, migrate, api, worker; healthchecks; localhost binding).
  - Verify that `docker compose up` works and the containers become healthy.
  - _Requirements: 1.1â€“1.3_

- [x] 9. End-to-end tests
  - Playwright fixtures starting real processes; success, degraded and network-error states; theme; keyboard; viewports.
  - _Requirements: 7.2â€“7.7_

- [x] 10. CI workflow
  - `.github/workflows/ci.yml`: lint, format, bandit, pip-audit, gitleaks, tests with PostgreSQL service, Docker build.
  - _Requirements: 8.3_

- [x] 11. Verification, documentation and commit
  - Run all checks; update README, TASKS, MEMORY and TRACEABILITY; secret scan; descriptive local commit on `feature/01-project-foundation`.
  - _Requirements: 8.2, 8.4_
