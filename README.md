# ArchivalIQ

> **Predict access. Optimize costs. Archive with confidence.**

ArchivalIQ is an adaptive, event-driven, policy-governed archival recommendation and management system for Amazon S3. It comes with a reproducible research framework.

*Academic title:* Adaptive Data Archival for Event-Driven Cloud Object Storage Using Access-Pattern Forecasting and Cost-Aware Policies. B.Tech CSE capstone, Mohan Babu University, Batch A11-1 (2026–2027), guided by Mrs. V. Jyothi.

## Current status

**Milestone M1: Foundation.** The following works today:

- Docker Compose stack: PostgreSQL 16, a one-shot migration job, the FastAPI API and a background worker.
- Health and readiness APIs that report real database, migration and worker-heartbeat status.
- A PostgreSQL-backed job queue (no job types are registered yet).
- The console's design system (light and dark themes), landing page and **System Health** page.
- Startup configuration validation that blocks unsafe live-mode or production settings.

All other capabilities (forecasting, cost and policy engine, recommendations, AWS integration, research lab) are specified but **not yet implemented**. See `TASKS.md` and `docs/MEMORY.md`.

## Quick start (local mode, no AWS credentials)

Prerequisites: Docker Desktop (with Compose v2) and Git. For running tests on the host you also need Python 3.12.

```powershell
git clone https://github.com/Vainavi-malapati/Data-Archival-Systems.git
cd Data-Archival-Systems
Copy-Item .env.example .env
# Edit .env: replace BOTH occurrences of the placeholder password (POSTGRES_PASSWORD and inside DATABASE_URL)
docker compose up --build -d
docker compose ps
```

Open http://127.0.0.1:8000/ for the landing page, or http://127.0.0.1:8000/app/system-health.html for System Health.

```powershell
curl.exe -s http://127.0.0.1:8000/api/v1/health/live
curl.exe -s http://127.0.0.1:8000/api/v1/health/ready
docker compose down          # stop; data volume is kept
```

## Developer setup and tests

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements/dev.txt -c requirements/constraints.txt
.\.venv\Scripts\python -m playwright install chromium     # browser for E2E tests (user cache, no admin rights)

# Lint and security checks
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
.\.venv\Scripts\bandit -c pyproject.toml -r backend
.\.venv\Scripts\pip-audit -r requirements/runtime.txt

# Unit tests (no database)
.\.venv\Scripts\python -m pytest -m unit

# Integration and E2E tests need a DISPOSABLE database whose name ends in _test
docker compose up -d db
docker compose exec db createdb -U archivaliq archivaliq_test
$env:TEST_DATABASE_URL = "postgresql+psycopg://archivaliq:<your-password>@127.0.0.1:55432/archivaliq_test"
.\.venv\Scripts\python -m pytest
```

## Repository layout

| Path | Responsibility |
|---|---|
| `backend/app/` | FastAPI application, configuration, database models, services, job queue, worker |
| `backend/alembic/` | Database migrations |
| `frontend/` | HTML/CSS/vanilla-JS console (served same-origin by the API) |
| `infrastructure/docker/` | Container image definition |
| `requirements/` | Pinned dependencies (runtime, dev, constraints lock) |
| `tests/` | Unit, integration and E2E tests |
| `docs/` | Product, architecture, security, research and operations documentation |
| `.kiro/` | Kiro steering and feature specifications |

Further directories (`archival_core/`, `ml/`, `research/`, `aws_adapter/`, `configs/`, `data/`, `scripts/`) are created by the specs that first need them.

## Documentation

Start with `docs/PRD.md` (what and why), `docs/SRS.md` (requirements), `docs/ARCHITECTURE.md` (how), `docs/RULES.md` (how we work) and `TASKS.md` (progress).

## Safety defaults

- No AWS access in local or research mode.
- Cloud mutations are disabled by default and require live mode, explicit configuration and per-operation administrator approval.
- Objects are never deleted automatically.
- Sample and synthetic data are always labelled.

## Licence

MIT. See `LICENSE`. Third-party datasets are **not** included and have their own terms (`docs/DATASET_CATALOG.md`).
