# Architecture Decisions

This file is the index of permanent technical decisions. Each decision has a record in `docs/adr/`. Changing an accepted decision requires a new ADR that supersedes it, plus user approval for major architecture changes.

| ADR | Decision | Status |
|---|---|---|
| [ADR-001](adr/ADR-001-modular-monolith.md) | Modular monolith with a separate worker process | Accepted |
| [ADR-002](adr/ADR-002-shared-archival-core.md) | Pure `archival_core` shared by the live system and the simulator | Accepted |
| [ADR-003](adr/ADR-003-job-queue-and-events.md) | PostgreSQL `SKIP LOCKED` job queue; SQS for live events | Accepted |
| [ADR-004](adr/ADR-004-authentication-providers.md) | Local (Argon2) and Cognito authentication providers | Accepted |
| [ADR-005](adr/ADR-005-versioned-pricing.md) | Versioned, region-specific TOML pricing with cited sources | Accepted |
| [ADR-006](adr/ADR-006-model-artifacts.md) | Checksum-verified model artifacts; no untrusted loading | Accepted |
| [ADR-007](adr/ADR-007-data-licensing.md) | No redistribution or copying of unlicensed data or code | Accepted |
| [ADR-008](adr/ADR-008-frontend-delivery.md) | Vendored libraries, same-origin static files, strict CSP | Accepted |
| [ADR-009](adr/ADR-009-implementation-order.md) | Cost and policy engine before forecasting | Accepted |
| [ADR-010](adr/ADR-010-python-dependency-management.md) | Python 3.12, pinned requirements and a constraints lock | Accepted |
| [ADR-011](adr/ADR-011-data-provenance.md) | Provenance labels and resolution-aware dataset adapters | Accepted |
