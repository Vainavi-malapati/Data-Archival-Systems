# Data Dictionary

This document describes the PostgreSQL schema. **Implemented** tables are defined in Alembic migrations under `backend/alembic/versions/`. **Planned** tables are the design target and will be finalised in their specs.

Conventions:

- All timestamps are `timestamptz` and stored in UTC.
- Primary keys are `uuid`, except reference tables (`smallint`) and append-heavy logs (`bigint identity`).
- Enumerations are `text` with `CHECK` constraints, which are easier to migrate than PostgreSQL enum types.
- Money is `numeric(20,10)` with a `currency` column.
- Sizes are `bigint` bytes.
- Every provenance-carrying table has `provenance text NOT NULL CHECK (provenance IN ('SAMPLE','SYNTHETIC','HISTORICAL','LIVE_AWS'))`.

## 1. Implemented (migration `0001_foundation`)

### `roles`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | smallint | PK | |
| `name` | text | UNIQUE, NOT NULL, CHECK in (`administrator`,`viewer`) | Seeded by the migration |
| `description` | text | NOT NULL | |

### `users`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | uuid | PK | |
| `email` | text | NOT NULL; UNIQUE on `lower(email)` | |
| `display_name` | text | NOT NULL | |
| `role_id` | smallint | FK → `roles.id`, NOT NULL | |
| `auth_provider` | text | NOT NULL, CHECK in (`local`,`cognito`) | |
| `password_hash` | text | NULL | Argon2id hash. Required when `auth_provider='local'` (CHECK). |
| `external_subject` | text | NULL; UNIQUE with `auth_provider` | Cognito `sub` |
| `is_active` | boolean | NOT NULL, default true | |
| `is_dev_account` | boolean | NOT NULL, default false | Refused outside local and test (FR-AUTH-003) |
| `created_at`, `updated_at` | timestamptz | NOT NULL, default `now()` | |
| `last_login_at` | timestamptz | NULL | |

### `audit_logs` (append-only)

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | bigint identity | PK | |
| `occurred_at` | timestamptz | NOT NULL, default `now()`; indexed | |
| `actor_type` | text | NOT NULL, CHECK in (`user`,`system`,`worker`) | |
| `actor_user_id` | uuid | FK → `users.id` ON DELETE SET NULL, NULL | |
| `actor_label` | text | NULL | For example a worker ID |
| `action` | text | NOT NULL; indexed | Dotted verb, for example `worker.started` |
| `target_type`, `target_id` | text | NULL | |
| `outcome` | text | NOT NULL, CHECK in (`success`,`failure`,`denied`) | |
| `request_id` | text | NULL | |
| `details` | jsonb | NOT NULL, default `{}` | Never contains secrets |

### `jobs`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | uuid | PK | |
| `job_type` | text | NOT NULL | Handler key |
| `status` | text | NOT NULL, CHECK in (`queued`,`running`,`succeeded`,`failed`,`dead`,`cancelled`) | `failed` means a retry is scheduled; `dead` means attempts are exhausted |
| `payload` | jsonb | NOT NULL, default `{}` | |
| `result` | jsonb | NULL | |
| `priority` | smallint | NOT NULL, default 100 | Lower runs first |
| `attempts` / `max_attempts` | integer | NOT NULL, default 0 / 3, CHECK `max_attempts >= 1` | |
| `run_after` | timestamptz | NOT NULL, default `now()` | Backoff scheduling |
| `locked_by`, `locked_at` | text / timestamptz | NULL | Lock older than the timeout is reclaimable |
| `cancel_requested` | boolean | NOT NULL, default false | Cooperative cancellation |
| `last_error` | text | NULL | Truncated to 2,000 characters |
| `idempotency_key` | text | UNIQUE (NULLs allowed) | |
| `progress` | real | NULL, CHECK 0–1 | |
| `created_at`, `updated_at`, `started_at`, `finished_at` | timestamptz | | |

Index: `ix_jobs_claimable (status, priority, run_after)`, partial on `status IN ('queued','failed')`.

### `worker_heartbeats`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `worker_id` | text | PK | `hostname:pid:uuid8` |
| `hostname` | text | NOT NULL | |
| `pid` | integer | NOT NULL | |
| `version` | text | NOT NULL | Application version |
| `status` | text | NOT NULL, CHECK in (`running`,`stopping`,`stopped`) | |
| `started_at` | timestamptz | NOT NULL | |
| `last_seen_at` | timestamptz | NOT NULL; indexed | |
| `jobs_processed` | bigint | NOT NULL, default 0 | |

## 2. Planned entities

| Table | Purpose | Key constraints | Spec |
|---|---|---|---|
| `sessions` | Server-side sessions | Hashed session ID PK; FK user; `expires_at` | 06 |
| `cloud_connections` | AWS account, region, role ARN (no secrets), mode | UNIQUE(name) | 07 |
| `buckets` | Allowlisted buckets | UNIQUE(connection_id, name); versioning and Object Lock flags | 07 |
| `objects` | Logical object (bucket + key) or dataset entity | UNIQUE(bucket_id, key); `provenance`; `dataset_id` NULL | 02/07 |
| `object_versions` | Version ID, ETag, size, storage class, `last_modified`, encryption, lock and hold status | UNIQUE(object_id, version_id) | 07 |
| `access_events` | Individual access events | UNIQUE(source, source_event_id); `event_time`, `ingested_at`, `operation`, `bytes`; `provenance` | 02/07 |
| `access_aggregates` | Per-period counts for aggregate sources | UNIQUE(object_id, period_start, resolution) | 02 |
| `feature_snapshots` | Feature vector at time *t* | `schema_version`, `resolution`, `unavailable_features` jsonb | 03 |
| `model_versions` | Registry metadata (FR-FCST-005) | UNIQUE(version); `artifact_sha256` | 03 |
| `predictions` | p7, p30, E[N30], uncertainty | FK snapshot and model | 03 |
| `pricing_configurations` | Versioned prices (ADR-005) | UNIQUE(region, effective_date, version); `content_sha256` | 04 |
| `policies`, `policy_versions` | Policy definitions (immutable versions) | UNIQUE(policy_id, version) | 04 |
| `policy_assignments` | Policy to bucket or prefix | | 04 |
| `recommendations` | Outcome and fields of master directive §17 | `outcome` CHECK; `expires_at`; `status` | 05 |
| `decision_receipts` | Immutable JSON receipt plus SHA-256 | 1:1 with recommendation | 05 |
| `policy_evaluation_results` | Per-validator result | FK recommendation | 04/05 |
| `approval_records` | Approve or reject, actor, reason | FK recommendation | 05 |
| `migration_operations` | Execution attempts | UNIQUE(idempotency_key) | 08 |
| `restore_requests` | Restore tier, days, status | | 08 |
| `dataset_manifests` | Manifest JSON plus checksums and licence status | | 02 |
| `experiments`, `experiment_runs`, `experiment_metrics` | Research runs and metrics | UNIQUE(run_id, metric, strategy, seed) | 09/10 |

## 3. Entity relationships (target)

```
roles 1─* users 1─* audit_logs (actor)
cloud_connections 1─* buckets 1─* objects 1─* object_versions
objects 1─* access_events | access_aggregates | feature_snapshots 1─* predictions *─1 model_versions
objects 1─* recommendations 1─1 decision_receipts
recommendations 1─* policy_evaluation_results *─1 policy_versions *─1 policies 1─* policy_assignments
recommendations 1─* approval_records ; recommendations 1─* migration_operations
objects 1─* restore_requests
dataset_manifests 1─* objects (research) ; experiments 1─* experiment_runs 1─* experiment_metrics
recommendations *─1 pricing_configurations ; experiment_runs *─1 pricing_configurations
```
