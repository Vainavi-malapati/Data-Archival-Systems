# ADR-011: Data provenance labelling and resolution-aware dataset adapters

- Status: Accepted (Phase 0 approval, §3 research data correction)
- Date: 2026-12-12

## Context

- The Dropbox data is weekly counts per namespace. It has no event timestamps, storage class or creation time.
- The IBM COS traces and CloudTrail events are timestamped per object.
- Synthetic workloads must never be mistaken for real data.

## Decision

- The `provenance` enum (`SAMPLE`, `SYNTHETIC`, `HISTORICAL`, `LIVE_AWS`) is a non-null column on datasets, objects, events and experiments. It is returned by the API and shown in the UI.
- Three adapters map sources to a shared `AccessSeries` that carries a `resolution` field: `WeeklyAggregateAdapter`, `EventTraceAdapter` and `SyntheticWorkloadAdapter`.
- Feature extractors compute only the features the resolution supports and list the rest as unavailable. Timestamps are never synthesised.
- Weekly targets map to 1-week and 4-week horizons and are documented as approximations of the 7-day and 30-day targets.

## Consequences

- Results from different sources are reported separately, with their resolution stated.
- Some features are absent for some sources, and models are trained per feature schema.
