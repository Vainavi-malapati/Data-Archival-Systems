# API Specification

- Base path: `/api/v1`
- Format: JSON (UTF-8). Timestamps are UTC ISO-8601 with a `Z` suffix.
- Machine-readable schema: OpenAPI at `/api/v1/openapi.json` and interactive docs at `/api/docs`. Both are served only when `APP_ENV` is `local` or `test`; they return 404 in staging and production.
- Conventions: SRS IO-001â€¦IO-005 and ERR-001â€¦ERR-004.

## 1. Common elements

### Headers

| Header | Direction | Notes |
|---|---|---|
| `X-Request-ID` | Request (optional) and response | If the client supplies a value matching `^[A-Za-z0-9._-]{8,64}$` it is echoed. Otherwise the server generates a UUID4. It appears in logs and error envelopes. |
| Security headers | Response | See `docs/SECURITY.md` Â§5. |

### Error envelope

```json
{ "error": { "code": "validation_error", "message": "Human-readable, safe text", "request_id": "â€¦", "details": [] } }
```

## 2. Implemented endpoints (spec 01)

### `GET /api/v1/health/live`

This endpoint checks the process only and never touches the database. It is used by the container healthcheck.

`200 OK`

```json
{ "status": "ok", "checked_at": "2026-12-12T10:00:00Z" }
```

### `GET /api/v1/health/ready`

Reports dependency status. Returns `200` when every **required** check is `ok`, and `503` otherwise. The body has the same shape in both cases.

```json
{
  "status": "ready",
  "checked_at": "2026-12-12T10:00:00Z",
  "app": { "name": "ArchivalIQ", "version": "0.1.0", "environment": "local", "operating_mode": "local" },
  "checks": {
    "database":   { "status": "ok", "required": true, "latency_ms": 1.8, "detail": null },
    "migrations": { "status": "ok", "required": true, "current_revision": "0001_foundation", "head_revision": "0001_foundation", "detail": null },
    "worker":     { "status": "ok", "required": true, "active_workers": 1, "last_heartbeat_at": "2026-12-12T09:59:55Z",
                    "age_seconds": 5.1, "stale_after_seconds": 45, "detail": null },
    "job_queue":  { "status": "ok", "required": false, "counts": { "queued": 0, "running": 0, "failed": 0, "dead": 0 }, "detail": null }
  }
}
```

| Check | `status` values | Meaning |
|---|---|---|
| `database` | `ok`, `unavailable` | `SELECT 1` within a timeout. `detail` holds the error class only, never connection strings. |
| `migrations` | `ok`, `pending`, `unknown` | Compares `alembic_version` with the script head. `unknown` means the database is unreachable or the version table is missing. |
| `worker` | `ok`, `stale`, `missing`, `unknown` | Newest `worker_heartbeats.last_seen_at` compared with `WORKER_STALE_AFTER_SECONDS`. `missing` means no heartbeat has ever been recorded. `required` follows `WORKER_REQUIRED_FOR_READINESS`. |
| `job_queue` | `ok`, `unknown` | Counts by status. Informational only. |

`status` is `ready` or `not_ready`.

### `GET /api/v1/system/info`

Static runtime facts used by the console's mode banner. No database access.

```json
{
  "name": "ArchivalIQ", "version": "0.1.0", "environment": "local",
  "operating_mode": "local", "allowed_provenance": ["SAMPLE", "SYNTHETIC"],
  "cloud_mutations_enabled": false, "auth_provider": "local", "aws_region": "ap-south-1"
}
```

## 3. Planned endpoints (defined in later specs)

Each later spec defines exact schemas and updates this section.

| Area | Endpoints | Spec |
|---|---|---|
| Auth | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `GET /auth/cognito/callback` | 06 |
| Users | `GET/PATCH /users`, `PATCH /users/{id}/role` | 06 |
| Datasets | `GET/POST /datasets`, `GET /datasets/{id}`, `POST /datasets/{id}/validate`, `GET /datasets/{id}/quality` | 02 |
| Connections & sync | `GET/POST /connections`, `POST /connections/{id}/sync` | 07 |
| Objects | `GET /objects` (filter, sort, page), `GET /objects/{id}`, `GET /objects/{id}/events`, `GET /objects/{id}/features` | 06/07 |
| Events | `GET /events`, `GET /events/stats`, `GET /events/dlq` | 07 |
| Pricing | `GET/POST /pricing`, `GET /pricing/{version}` | 04 |
| Policies | `GET/POST /policies`, `GET/PUT /policies/{id}`, `POST /policies/{id}/assignments`, `POST /policies/what-if` | 04/09 |
| Cost simulation | `POST /simulate/cost` | 04 |
| Forecasts & models | `GET /models`, `GET /models/{version}`, `GET /objects/{id}/forecast` | 03 |
| Recommendations | `GET /recommendations`, `GET /recommendations/{id}`, `GET /recommendations/{id}/receipt`, `POST /recommendations/{id}/approve`, `POST /recommendations/{id}/reject`, `POST /recommendations/generate` | 05 |
| Operations | `POST /operations/{id}/dry-run`, `POST /operations/{id}/execute`, `GET /operations/{id}` | 08 |
| Restores | `GET/POST /restores`, `GET /restores/{id}` | 08 |
| Experiments | `GET/POST /experiments`, `GET /experiments/{id}`, `POST /experiments/{id}/runs`, `POST /runs/{id}/cancel`, `GET /runs/{id}/metrics`, `GET /runs/{id}/export?format=csv|json`, `GET /runs/{id}/figures/{name}` | 09/10 |
| Audit | `GET /audit-logs` | 06 |
| Dashboard | `GET /dashboard/summary` | 06 |
