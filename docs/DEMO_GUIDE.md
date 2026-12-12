# Demonstration Guide

The whole demonstration runs offline on one laptop: synthetic data, simulated costs, simulated storage-class changes. Say this explicitly during the demo. Every page shows the mode banner (`LOCAL · SAMPLE · SYNTHETIC · Cloud mutations: Disabled`).

## 1. Start (about 2–4 min the first time, under 1 min afterwards)

```powershell
# Docker Desktop must be running.
cd "C:\Users\Vainavi\Data Archival Systems\Data Archival Systems project\Data-Archival-Systems"
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
```

The script:

- creates `.env` if it is missing;
- builds and starts `db`, `migrate`, `api` and `worker`;
- waits for readiness;
- generates the demo dataset **only if none exists**.

Open **http://127.0.0.1:8000/app/overview.html**.

**Fresh start before the presentation** (deletes only demo data; asks you to type RESET):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -Reset
```

You can also reset from the Datasets page: type RESET, click *Reset demo data*, then *Generate demo dataset*. Generation takes about 20 s and trains the model too.

## 2. Script (15 steps)

| # | Page | Action | What to point out |
|---|---|---|---|
| 1 | Terminal | `scripts\demo.ps1`, then `scripts\public.ps1`; sign in | One-command start; free HTTPS URL; login required (admin vs viewer roles). Visitors can use **Try live demo** or **Create account** for read-only access |
| 2 | Datasets | Show the dataset and click **Manifest** | Seed, object/event counts, period, known limitations; SYNTHETIC label |
| 3 | Access intelligence | Show the active model; optionally click **Train / retrain model** | Purged chronological splits; LR/RF vs baselines; calibration; uncertainty evidence |
| 4 | Overview | KPIs and charts | All values from the API; savings labelled *estimated*; costs *simulated* |
| 5 | Object explorer | Search `payment-gateway` | Dormant 3.2 GB log in STANDARD |
| 6 | Object details | History chart, forecast (P(30 d) about 3%) | Forecast from the trained model |
| 7 | Object details | Cost comparison table | GLACIER cheapest even after restore, transition and 90-day commitment |
| 8 | Recommendations | Open its **Receipt** | TRANSITION → GLACIER; candidates, validators, rejected alternatives, versions |
| 9 | Explorer → `contract-SYN-0001` | Receipt shows **BLOCKED** | Policy Shield: protected object; ML cannot override |
| 10 | Policy management | finance-records: set max retrieval delay 1 → 12, click **Preview impact** | What-if preview without saving (optionally save, which creates a new version and an audit entry) |
| 11 | Live activity | Select `payment-gateway…`, click **Start**, set burst 60, click **Generate burst** | Banner: LIVE SYNTHETIC WORKLOAD — LOCAL SIMULATION; events enter the real pipeline |
| 12 | Live activity | Wait about 5–10 s | Recommendation changes TRANSITION:GLACIER → KEEP:STANDARD (trigger: event); click **Stop** |
| 13 | Recommendations | Filter *Pending approval*, **Review** a backup, **Approve** | Revalidation, then SIMULATED transition; the follow-up recommendation is KEEP or DEFER (cooldown) |
| 14 | Audit log | Filter *Migrations* | `migration.simulated` entry with actor and details |
| 15 | Research lab → Results | Show the completed experiment (or click **Run experiment**, about 3 min); download CSV/JSON | Actual results, including the **negative result** that A3 beat B5 (see `docs/DEMO_RESULTS.md`) |

**Tip:** run the experiment *before* the presentation. While an experiment runs, the single worker delays event re-evaluations.

## 3. Other commands

```powershell
# Model training (also done automatically during demo generation)
curl.exe -s -X POST http://127.0.0.1:8000/api/v1/models/train

# Research experiment (or use the Research laboratory page)
'{"name":"Baseline comparison","seeds":[101,102,103],"num_objects":300,"days":180}' | Set-Content exp.json -Encoding ascii
curl.exe -s -X POST -H "Content-Type: application/json" --data-binary "@exp.json" http://127.0.0.1:8000/api/v1/experiments

# Logs, stop
docker compose logs -f api worker
docker compose stop
```

## 4. Troubleshooting

| Symptom | Fix |
|---|---|
| `docker compose failed` | Start Docker Desktop and wait until it reports *running* |
| Page shows "API could not be reached" | `docker compose ps`; `docker compose logs api` |
| System health shows worker *missing/stale* | `docker compose restart worker` |
| Generate button disabled | A demo dataset already exists. Reset first (Datasets page) |
| Live burst does not change the recommendation | Make sure no experiment is running (Research lab); check *Re-evaluations queued* on Live activity |
| Laptop slow | Stop other apps. The stack uses about 350 MB idle; the worker is capped at 1.5 GB |
| Port 8000 or 55432 in use | Set `API_HOST_PORT` / `POSTGRES_HOST_PORT` in `.env` |

## 5. Without Docker (fallback)

This needs a local PostgreSQL 16 and Python 3.12:

1. Create a database and set `DATABASE_URL` in the environment.
2. Run `.\.venv\Scripts\alembic -c backend\alembic.ini upgrade head`.
3. Set `$env:PYTHONPATH="backend;."`.
4. Start the API: `.\.venv\Scripts\python -m uvicorn --factory app.main:create_app --port 8000`.
5. In a second terminal, start the worker: `.\.venv\Scripts\python -m app.worker`.

This path is not rehearsed; Docker is the supported path.
