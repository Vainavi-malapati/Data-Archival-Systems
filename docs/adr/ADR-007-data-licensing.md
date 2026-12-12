# ADR-007: Third-party data and code licensing policy

- Status: Accepted
- Date: 2026-12-12

## Context

The base-paper repositories (`FlavioAAMotta/multi-class`, `FlavioAAMotta/dropboxCollectedData`) declare no licence (the GitHub API reports `license: null`, inspected 2026-12-12). Without a licence, the default is "all rights reserved".

## Decision

1. Do not copy code from unlicensed repositories. The base-paper method is re-implemented independently from the published paper (R1, which is CC BY 4.0).
2. Do not commit or redistribute third-party raw data. Acquisition scripts download it into git-ignored `data/raw/` and record checksums in a manifest.
3. Historical datasets with unresolved licensing are blocked from research import until a permission reference (for example, the authors' email approval) is recorded (FR-DATA-007). A draft permission request is in `docs/DATASET_CATALOG.md`. It is not sent without user approval.
4. Licensed datasets (for example CC-BY traces) are used with the required attribution.

## Consequences

- Historical experiments depend on obtaining permission (OD-2). Development continues on labelled synthetic fixtures.
