# ADR-006: Model artifact format and trusted loading

- Status: Accepted
- Date: 2026-12-12

## Context

Pickle-based formats (joblib) can execute code when loaded (SEC-ART-001).

## Decision

- XGBoost models are saved in the native JSON or UBJ format.
- scikit-learn models are saved with joblib only by our own training pipeline, into `artifacts/models/<version>/`, with their SHA-256 hash recorded in `model_versions`.
- The loader refuses any file whose hash does not match the registry, and refuses paths outside the artifacts root.
- Externally supplied artifacts are never loaded.
- Artifacts are git-ignored. Metadata (FR-FCST-005) is stored in the database and in a sidecar JSON file.

## Consequences

- Reproducible, tamper-evident artifacts.
- Artifacts must be regenerated or transferred out-of-band for deployment. This is documented in `docs/DEPLOYMENT.md`.
