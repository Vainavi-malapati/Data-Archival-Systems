# ADR-002: Shared pure `archival_core` package for all decision logic

- Status: Accepted
- Date: 2026-12-12

## Context

The research simulator and the live application must make identical decisions. Otherwise experimental results would not describe the product (C-7).

## Decision

Feature engineering, the forecasting interface, uncertainty, cost, policy, optimisation, migration control and explanation generation live in `archival_core/`. The package has no I/O and no framework imports. Its inputs are plain dataclasses, and pricing, policies, models and the clock are injected. The live services and `research/` both call it.

## Consequences

- One implementation, unit-testable without a database or AWS.
- An import-boundary test enforces NFR-MAIN-001.
- Adapters must convert ORM rows and trace records to core types, which adds a small amount of mapping code.
