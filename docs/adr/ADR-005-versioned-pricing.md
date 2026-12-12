# ADR-005: Versioned, region-specific pricing configurations

- Status: Accepted
- Date: 2026-12-12

## Context

Cost results must be reproducible and traceable to official AWS prices (FR-COST-001). Prices change over time.

## Decision

- Pricing files are TOML, read with the standard-library `tomllib`, and stored in `configs/pricing/<region>/<effective-date>.toml`.
- Each file records the region, currency, effective date, source URLs, retrieval date and per-class components: storage per GB-month, requests per 1,000, retrieval per GB, transition per 1,000, minimum billable size, minimum duration and metadata overhead.
- Files are loaded into the `pricing_configurations` table with a content checksum.
- Recommendations and experiments reference the pricing version ID.
- No price is entered without a cited source. Values are verified against official pages when spec 04 starts.

## Consequences

- Any result can be recomputed with its exact prices.
- Price updates are new versions, never edits to existing ones.
