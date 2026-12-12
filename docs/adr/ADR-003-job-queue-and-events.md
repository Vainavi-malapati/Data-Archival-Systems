# ADR-003: PostgreSQL job queue for local and research work; SQS for live AWS events

- Status: Accepted
- Date: 2026-12-12

## Context

Experiments, synchronisation and re-evaluation must not block HTTP requests. Adding Redis or Celery would introduce infrastructure that is not in the approved stack.

## Decision

- A `jobs` table, claimed with `SELECT … FOR UPDATE SKIP LOCKED`. It supports status, attempts and `max_attempts`, a `run_after` backoff time, `locked_by`/`locked_at` with stale-lock reclaim, `cancel_requested` and a unique `idempotency_key`.
- In live mode, CloudTrail S3 data events reach the worker through EventBridge and SQS, with a dead-letter queue configured on the SQS queue. The worker converts messages into database rows and jobs.
- Workers record their liveness in a `worker_heartbeats` table.

## Consequences

- No extra services locally. Jobs are transactional with application data.
- Throughput is limited by PostgreSQL, which is sufficient for the expected volume (NFR-PERF-003 will be measured).
- Delivery semantics are at-least-once, so handlers must be idempotent (NFR-REL-001).
