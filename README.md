# ArchivalIQ

> **Predict access. Optimize costs. Archive with confidence.**

ArchivalIQ is an adaptive, event-driven, policy-governed archival recommendation system for Amazon S3 object storage, with a reproducible research framework.

*Academic title:* Adaptive Data Archival for Event-Driven Cloud Object Storage Using Access-Pattern Forecasting and Cost-Aware Policies. B.Tech CSE capstone, Mohan Babu University, Batch A11-1 (2026–2027), guided by Mrs. V. Jyothi.

## Current status: local demonstration build

The build runs fully offline on an 8 GB laptop, using **synthetic data**, **simulated costs** (demonstration pricing assumptions, not verified AWS prices) and **simulated storage-class changes**. No AWS resources are read or modified.

Working end to end:

| Capability | Where |
|---|---|
| Seeded synthetic workload generator, dataset manifest, CSV import, safe demo reset | Datasets page, `archival_core/workload.py` |
| Object explorer and details: search, filters, pagination, access-history chart | Object explorer |
| Forecasting: recency and moving-average baselines, Logistic Regression and Random Forest; purged chronological splits; isotonic calibration; checksum-verified model registry | Access intelligence, `archival_core/forecasting.py` |
| Cost engine: storage, requests, retrieval, restore, transition, minimum duration, minimum billable size, early exit, metadata overhead, commitment beyond the horizon | Cost simulator, `archival_core/cost.py` |
| Policy Shield: allowed classes, protected objects, retrieval SLA, savings thresholds, residency, cooldown, history, uncertainty; ALLOW / DENY / DEFER; what-if preview; versioned edits | Policy management, `archival_core/policy.py` |
| Recommendations: KEEP / TRANSITION / DEFER / BLOCKED with decision receipts and explanations; approve or reject | Recommendations, `archival_core/decision.py` |
| Live event simulation through the real ingestion pipeline, dedup, event-triggered re-evaluation | Live activity, `backend/app/services/events.py` |
| Simulated migration (revalidation, audit, cooldown follow-up) and simulated restore | Recommendations / Object details |
| Research laboratory: replay of B1–B5 plus ablations A1–A3, CSV/JSON exports, 9 figures | Research laboratory, Results & reports |
| Accounts: instant registration, **Try live demo** guest sessions, forgot/reset password (single-use 30-minute tokens), profile and change password; Argon2id, signed HttpOnly cookies, CSRF header, rate limits; administrator and viewer roles enforced on the server; viewers see synthetic demo data only | Login page, `backend/app/auth.py` |
| Audit log, system health, light and dark themes, responsive layout | Audit log, System health |

Actual experiment results, including negative ones, are in [`docs/DEMO_RESULTS.md`](docs/DEMO_RESULTS.md). Limitations are in [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md).

## Quick start

Prerequisites: Docker Desktop (running) and Git.

```powershell
git clone https://github.com/Vainavi-malapati/Data-Archival-Systems.git
cd Data-Archival-Systems
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -AdminEmail you@example.com   # prints a generated password ONCE
powershell -ExecutionPolicy Bypass -File scripts\public.ps1                             # optional: free public HTTPS URL
```

- Local URL: **http://127.0.0.1:8000/app/login.html**. Sign in with the administrator email and the printed password.
- Forgotten password: `scripts\demo.ps1 -AdminEmail you@example.com -ResetPassword`.
- Visitors: **Try live demo** (no sign-up, 2-hour read-only guest session) or **Create account** (instant read-only viewer). Viewers see only synthetic demo datasets; their what-if previews are rolled back and never affect other users. Administrators manage users on **User management** (role, suspend, deactivate, issue reset links).
- Forgot password: without SMTP settings the request is recorded and the administrator clicks **Create reset link** on User management, then sends the link to the user. With `SMTP_*` and `PUBLIC_BASE_URL` set in `.env`, the link is emailed automatically.
- Fresh demo data: `scripts\demo.ps1 -Reset` (asks for confirmation; deletes only demo data).
- Public URL (`scripts\public.ps1`): a free Cloudflare Quick Tunnel (`https://<random>.trycloudflare.com`). No account, no cost, no AWS. It works only while this laptop, Docker and the tunnel run, and the URL changes on every restart. All console pages require sign-in.

The step-by-step demo script is in [`docs/DEMO_GUIDE.md`](docs/DEMO_GUIDE.md).
## Developer setup and tests

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements/dev.txt -c requirements/constraints.txt
.\.venv\Scripts\python -m playwright install chromium

.\.venv\Scripts\ruff check . ; .\.venv\Scripts\ruff format --check .
.\.venv\Scripts\bandit -c pyproject.toml -r backend scripts archival_core
.\.venv\Scripts\pip-audit -r requirements/runtime.txt

.\.venv\Scripts\python -m pytest -m unit
docker compose up -d db
docker compose exec db createdb -U archivaliq archivaliq_test     # disposable test DB (name must end in _test)
$env:TEST_DATABASE_URL = "postgresql+psycopg://archivaliq:<your-password>@127.0.0.1:55432/archivaliq_test"
.\.venv\Scripts\python -m pytest --cov
```

## Repository layout

| Path | Responsibility |
|---|---|
| `archival_core/` | Pure decision core shared by the app and the replay simulator: pricing, cost, policy, features, forecasting, decision, workload, replay |
| `backend/app/` | FastAPI API, services, job queue, worker (handlers, live simulator thread) |
| `backend/alembic/` | Migrations `0001_foundation`, `0002_domain` |
| `frontend/` | HTML/CSS/vanilla-JS console (13 pages), vendored Chart.js and Lucide |
| `configs/pricing/` | Versioned pricing (demonstration assumptions, `verified = false`) |
| `scripts/` | `demo.ps1`; frontend build helpers |
| `tests/` | Unit, integration and Playwright E2E tests |
| `docs/` | Specifications, demo guide, results (`docs/results/`), limitations |

## Safety defaults

- No AWS access.
- Live mode refuses demo actions and simulated execution.
- Objects are never deleted.
- Demo reset touches only datasets flagged as demo data.
- Every page labels data provenance and the simulated nature of costs and operations.

## Licence

MIT. See `LICENSE`. Third-party datasets are not included (`docs/DATASET_CATALOG.md`).
