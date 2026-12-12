# Requirements Document: 01 Project Foundation

## Introduction

This spec establishes the runnable foundation of ArchivalIQ:

- Python 3.12 project configuration and pinned dependencies;
- a FastAPI application backed by PostgreSQL through SQLAlchemy and Alembic;
- the initial schema (roles, users, audit logs, jobs, worker heartbeats);
- a background worker with a persisted heartbeat;
- health and readiness APIs;
- secure HTTP headers and startup configuration validation;
- structured logging;
- the frontend design system with a functional System Health page;
- Docker Compose, automated tests and a CI workflow.

It implements SRS IDs FR-OPS-001..009, SEC-CFG-001..003, SEC-HDR-001, SEC-SECRET-001 (logs), SEC-DEP-001, NFR-MAIN-002 and NFR-USE-002, plus subsets of FR-AUD-001, FR-UI-003 and FR-UI-005.

## Requirements

### Requirement 1: Local startup without AWS

**User Story:** As a developer, I want to start the whole stack with one command and no cloud credentials, so that I can develop and demonstrate the product locally.

#### Acceptance Criteria

1. WHEN `docker compose up --build -d` is run with a `.env` derived from `.env.example` THEN the system SHALL start `db`, run `migrate` to completion, and start `api` and `worker`.
2. WHEN the stack runs in `local` mode THEN the system SHALL NOT require or read AWS credentials.
3. WHEN containers publish ports THEN they SHALL bind to `127.0.0.1` only.

### Requirement 2: Database schema and migrations

**User Story:** As a maintainer, I want versioned, reversible migrations, so that schema changes are reproducible.

#### Acceptance Criteria

1. WHEN `alembic upgrade head` runs on an empty database THEN the system SHALL create `roles`, `users`, `audit_logs`, `jobs` and `worker_heartbeats` with the constraints in `docs/DATA_DICTIONARY.md`, and seed the roles `administrator` and `viewer`.
2. WHEN `alembic downgrade base` followed by `alembic upgrade head` runs on a disposable database THEN both SHALL succeed and the final schema SHALL equal the first upgrade.
3. All timestamp columns SHALL be `timestamptz`.

### Requirement 3: Liveness and readiness

**User Story:** As an operator, I want health endpoints that reflect real dependency state, so that failures are detected quickly.

#### Acceptance Criteria

1. WHEN `GET /api/v1/health/live` is requested THEN the system SHALL return HTTP 200 without contacting the database.
2. WHEN `GET /api/v1/health/ready` is requested and the database is reachable, migrations are at head and a fresh worker heartbeat exists THEN the system SHALL return HTTP 200 with `status: ready`.
3. IF the database is unreachable THEN readiness SHALL return HTTP 503 with `checks.database.status = unavailable`, and `detail` SHALL NOT contain connection strings or credentials.
4. IF migrations are not at head THEN readiness SHALL return 503 with `checks.migrations.status = pending`.
5. IF no heartbeat exists THEN `checks.worker.status` SHALL be `missing`. IF the newest heartbeat is older than `WORKER_STALE_AFTER_SECONDS` THEN it SHALL be `stale`. WHEN `WORKER_REQUIRED_FOR_READINESS=true` THEN either state SHALL cause HTTP 503.
6. Readiness SHALL report job counts by status as an informational, non-required check.

### Requirement 4: Worker and job queue

**User Story:** As a developer, I want a reliable background worker, so that long tasks never block HTTP requests.

#### Acceptance Criteria

1. WHEN the worker runs THEN it SHALL upsert its `worker_heartbeats` row every `WORKER_HEARTBEAT_INTERVAL_SECONDS`.
2. WHEN the worker starts and stops gracefully THEN it SHALL write `worker.started` and `worker.stopped` audit entries and set its heartbeat status accordingly.
3. WHEN two workers poll concurrently THEN each queued job SHALL be claimed by at most one worker (`FOR UPDATE SKIP LOCKED`).
4. WHEN a handler raises THEN the job SHALL be rescheduled with exponential backoff until `max_attempts`, then marked `dead` with `last_error`.
5. IF a job type has no registered handler THEN the job SHALL be marked `dead` with the reason `no handler registered for job_type`.
6. WHEN a running job's lock is older than the lock timeout THEN it SHALL become claimable again.
7. WHEN `cancel_requested` is true before a job is claimed THEN it SHALL be marked `cancelled` and not executed.

### Requirement 5: Configuration safety

**User Story:** As a security-conscious administrator, I want unsafe configurations rejected at startup, so that local defaults never reach production and cloud mutations are never enabled accidentally.

#### Acceptance Criteria

1. IF `OPERATING_MODE=live` without `AUTH_PROVIDER=cognito`, the Cognito settings and a non-empty `AWS_ALLOWED_BUCKETS` THEN startup SHALL fail with a message naming the missing settings (SEC-CFG-001).
2. IF `CLOUD_MUTATIONS_ENABLED=true` and the mode is not `live` THEN startup SHALL fail (SEC-CFG-002).
3. IF `APP_ENV` is `staging` or `production` and any of the following holds: dev accounts allowed, local auth selected, HTTPS enforcement off, or `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` present in the environment THEN startup SHALL fail (SEC-CFG-003).
4. The database URL SHALL NOT appear in logs or in `repr()` of the settings.

### Requirement 6: HTTP security and logging

**User Story:** As a security reviewer, I want secure defaults on every response and traceable logs.

#### Acceptance Criteria

1. Every response SHALL include the headers listed in `docs/SECURITY.md` §5. HSTS SHALL be included only when `ENFORCE_HTTPS=true`.
2. Every response SHALL include `X-Request-ID`. A valid client-supplied ID SHALL be echoed, and an invalid one SHALL be replaced.
3. Logs SHALL be single-line JSON with `timestamp`, `level`, `logger`, `message` and `request_id` (when available). Fields whose names indicate secrets SHALL be redacted.

### Requirement 7: Frontend foundation and System Health page

**User Story:** As an administrator, I want a consistent console with a System Health page, so that I can see real system status.

#### Acceptance Criteria

1. The frontend SHALL use only HTML, CSS and vanilla ES modules, with no inline scripts and no third-party network requests.
2. WHEN the System Health page loads THEN it SHALL show a loading state, then render values from `/api/v1/health/ready`: overall status, each check's status, database latency, migration revisions, worker heartbeat age and job counts.
3. IF readiness returns 503 THEN the page SHALL show the failing checks as errors, using the response body.
4. IF the request fails (network error) THEN the page SHALL show an error state with a working Retry button.
5. Every console page SHALL show a mode banner from `/api/v1/system/info` with the operating mode, allowed provenance and cloud-mutation state.
6. The sidebar SHALL list only functional pages. The theme toggle SHALL switch and persist light and dark themes. All controls SHALL be keyboard operable with visible focus.
7. Layouts SHALL be usable at 375 px and 1440 px widths.

### Requirement 8: Quality gates

**User Story:** As the team, we want automated checks on every change.

#### Acceptance Criteria

1. Ruff lint and format checks, bandit and pip-audit SHALL pass.
2. Unit, integration and E2E tests SHALL pass locally against a disposable `*_test` database.
3. A GitHub Actions workflow SHALL run lint, security checks, tests against a PostgreSQL service and the Docker build.
4. No secrets, datasets or model artifacts SHALL be committed.
