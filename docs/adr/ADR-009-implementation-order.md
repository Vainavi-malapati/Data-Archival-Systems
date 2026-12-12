# ADR-009: Build the deterministic cost and policy engine before forecasting

- Status: Accepted (approved in the Phase 0 response)
- Date: 2026-12-12

## Context

The master directive lists the phases with forecasting (Phase 4) before cost and policy (Phase 5).

## Decision

Implement spec 04 (cost and policy) before spec 03 (features and forecasting). The cost and policy engine is deterministic and can be fully tested with fixed inputs. Forecasting then plugs into a verified decision pipeline through a `Forecaster` interface. A recency heuristic can serve as the first implementation.

## Consequences

- Critical cost and policy correctness is established early, including the 80% coverage target.
- The phase numbering in the master directive remains the reporting reference. `TASKS.md` records the execution order.
