# ADR-010: Python 3.12 with pinned requirement files and a constraints lock

- Status: Accepted
- Date: 2026-12-12

## Context

The project requires reproducible installs without adding new tooling beyond pip.

## Decision

- Python 3.12 only (`requires-python = ">=3.12,<3.13"`). Local work uses `.venv` created with `py -3.12 -m venv .venv`. Docker uses a `python:3.12-slim` image.
- `requirements/runtime.txt` pins the direct runtime dependencies (`==`).
- `requirements/dev.txt` includes the runtime file plus lint, security and test tools.
- `requirements/constraints.txt` is the full resolved `pip freeze` of the dev environment, applied with `-c` for reproducibility.
- Optional research dependencies (pandas, numpy, pyarrow, scikit-learn, xgboost, matplotlib, shap, imbalanced-learn) will go into `requirements/research.txt` when spec 02/03 needs them.
- Tool configuration lives in `pyproject.toml`.

## Consequences

- Plain `pip` keeps installs reproducible.
- Upgrading means updating the pins, regenerating the constraints and running CI.
