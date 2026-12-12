# ADR-001: Modular monolith with a separate worker process

- Status: Accepted (Phase 0 approval)
- Date: 2026-12-12

## Context

The product needs an API, background event processing, scheduled jobs and long-running experiments. The team has four students, a single deployment host and a limited budget.

## Decision

Use one Python codebase with two entry points: the FastAPI API (`app.main:app`) and the worker (`python -m app.worker`). Both share the domain package, the repositories and PostgreSQL. Module boundaries follow the layers in `docs/ARCHITECTURE.md`.

## Consequences

- Simple deployment, one image and transactional consistency.
- The worker scales separately from the API by running more replicas.
- The API and worker share a database, so a database outage affects both. Readiness reports it.
- Splitting into services later would require new message contracts. This is not planned.
