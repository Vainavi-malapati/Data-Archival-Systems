---
inclusion: always
---

# Technology rules

- **Python 3.12 only.** Use the virtual environment at `.venv` (`py -3.12 -m venv .venv`). Pinned dependencies are in `requirements/` (ADR-010). Add a dependency only when the slice needs it, and record why.
- **Backend:** FastAPI, Pydantic v2 and pydantic-settings, SQLAlchemy 2.x, Alembic, PostgreSQL 16 through psycopg 3.
- **Frontend:** semantic HTML5, CSS3 and vanilla ES modules. Chart.js and Lucide are vendored in `frontend/vendor/`. **No** React, Vue, Angular, Next.js, TypeScript, Tailwind or CDNs. No inline scripts or styles (CSP).
- **ML/research:** pandas, NumPy, PyArrow, scikit-learn, XGBoost where justified, Matplotlib, SHAP (optional). imbalanced-learn is for the base-paper reproduction only.
- **AWS:** Boto3, behind ports in `aws_adapter/`. Tests use `FakeS3Adapter` or moto. Region defaults to `ap-south-1` and is configurable.
- **Background work:** PostgreSQL `jobs` table with `FOR UPDATE SKIP LOCKED` locally; SQS in live mode (ADR-003).
- **Quality tools:** Ruff (lint and format), bandit, pip-audit, gitleaks (CI), pytest, pytest-playwright.
- **Containers:** `infrastructure/docker/Dockerfile` (python:3.12-slim, non-root). Docker Compose binds ports to 127.0.0.1 only.
- Timestamps are timezone-aware UTC. Money uses `Decimal` in the cost path.
