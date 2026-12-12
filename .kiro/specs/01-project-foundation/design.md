# Design Document: 01 Project Foundation

## Overview

This spec builds the skeleton described in `docs/ARCHITECTURE.md`: a FastAPI API and a worker sharing one codebase (`backend/app`) and one PostgreSQL database. The frontend is served same-origin as static files. No domain logic (`archival_core`) is introduced in this spec.

## Components

```
backend/app/
  __init__.py            version
  config.py              Settings (pydantic-settings) + safety validation
  main.py                create_app(): middleware, routers, static files
  observability/logging.py   JSON formatter, redaction, request-id contextvar
  middleware/request_id.py   X-Request-ID handling
  middleware/security_headers.py
  db/base.py             DeclarativeBase + naming convention
  db/session.py          engine/sessionmaker factory (pool_pre_ping, connect timeout)
  db/models.py           Role, User, AuditLog, Job, WorkerHeartbeat
  services/health.py     check_database, check_migrations, check_worker, check_jobs, aggregate
  services/audit.py      record() helper
  jobs/queue.py          enqueue, claim (SKIP LOCKED), complete, fail(backoff), reclaim, cancel
  worker/__main__.py     entry point: python -m app.worker
  worker/runner.py       Worker loop: heartbeat thread + poll loop + signal handling
  worker/heartbeat.py    upsert heartbeat
  api/v1/health.py       /health/live, /health/ready
  api/v1/system.py       /system/info
backend/alembic/ (env.py, versions/0001_foundation.py), backend/alembic.ini
frontend/ index.html, app/system-health.html, css/{tokens,base,layout,components}.css,
          js/{api/client.js, config/navigation.js, components/{shell,theme,icons,status}.js,
              pages/{landing,system-health}.js}, vendor/lucide/
infrastructure/docker/Dockerfile, docker-compose.yml, .dockerignore
requirements/{runtime,dev,constraints}.txt, pyproject.toml
tests/{conftest.py, unit/, integration/, e2e/}
.github/workflows/ci.yml
```

## Key design decisions

1. **Readiness aggregation is a pure function.** `aggregate(checks) -> (status, http_code)` is unit-tested independently of I/O. Each check returns a dataclass with `status`, `required` and its details.
2. **Migration head detection** uses Alembic's `ScriptDirectory`, read from `backend/alembic`, and compares it with `alembic_version.version_num`. The head is computed once at startup.
3. **Database failure isolation:** the engine uses `connect_timeout=3` and `pool_pre_ping=True`. Every readiness check catches `SQLAlchemyError` and reports the exception class name only.
4. **Worker heartbeat** runs on a dedicated thread with its own session, so a long job cannot make the worker look stale. The poll loop claims one job at a time. `SIGINT`/`SIGTERM` set a stop event, then the worker marks its heartbeat `stopped` and writes the `worker.stopped` audit entry.
5. **Job claiming:**

   ```sql
   SELECT … FROM jobs
   WHERE status IN ('queued','failed') AND run_after <= now() AND cancel_requested = false
   ORDER BY priority, run_after
   LIMIT 1
   FOR UPDATE SKIP LOCKED
   ```

   The claimed row is updated to `running` in the same transaction. Stale-lock reclaim moves `running` jobs whose `locked_at` is older than the timeout back to `failed`, with an incremented attempt count. Backoff is `min(base · 2^(attempts−1), max)` seconds.
6. **Handler registry** is a dict injected into the `Worker`. The production registry is empty in this spec, which is documented. Tests inject handlers explicitly.
7. **Request ID** is stored in a `contextvars.ContextVar` and read by the log formatter.
8. **Security headers** are added by pure ASGI middleware, which also covers static file responses.
9. **Static files:** `StaticFiles(directory=frontend, html=True)` is mounted at `/` after the API routers. API paths take precedence.
10. **Frontend:**
    - `client.js` wraps `fetch` with a timeout (`AbortController`) and returns `{ok, status, data, requestId, error}`.
    - `shell.js` renders the sidebar from `navigation.js` (only entries with `available: true`), the top bar, the theme toggle and the mode banner. All rendering uses DOM APIs.
    - The System Health page has an auto-refresh checkbox (15 s) and a Refresh button.
11. **Icons:** Lucide UMD is vendored at a pinned version with its licence. `icons.js` calls `lucide.createIcons()` after rendering.

## Data models

See `docs/DATA_DICTIONARY.md` §1.

## Error handling

- Readiness returns 503 with the full body, never an unhandled 500.
- Configuration errors raise at import or startup with clear, secret-free messages.
- The frontend maps network errors and timeouts to the error state, and 503 to the degraded state with per-check details.

## Testing strategy

- **Unit:** settings validation matrix; readiness aggregation; header middleware; log redaction and request-ID propagation; backoff computation.
- **Integration** (disposable database; the fixture refuses any name that does not end in `_test`): migration round trip; readiness happy path and failures (unreachable DB URL, missing heartbeat, stale heartbeat, pending migration simulated by downgrading); job queue semantics, including concurrent claim with two sessions; worker heartbeat and audit persistence using a real `Worker` with a short interval.
- **E2E (Playwright):** the fixtures start a real uvicorn API (and a real worker process) on free ports against the test database, plus a second API whose database URL points at a closed port, for a real 503. Tests cover the success state, the degraded state, a simulated network failure (`page.route` abort, disclosed), theme persistence, keyboard focus and the 375/1440 px layouts.
