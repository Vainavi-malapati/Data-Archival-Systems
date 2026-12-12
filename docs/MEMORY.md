# Project Memory

The current project state. Permanent decisions are in `docs/DECISIONS.md`; progress in `TASKS.md`.

## Current status (2026-12-12, end of day)

- Branch `feature/demo-p0` (local commits only; nothing pushed).
- **The local demonstration build is complete and verified:** P0-A to P0-K, plus an audit page and a demo script.
- The demo is ready: the stack is running, the clean demo dataset is loaded (seed 20261212: 300 objects, 27,930 events, model `fc-20261212-130001`), and the default experiment has completed.
- Guide: `docs/DEMO_GUIDE.md`. Actual results: `docs/DEMO_RESULTS.md`. Limitations: `docs/KNOWN_LIMITATIONS.md`.

## Verification evidence (2026-12-12)

| Check | Result |
|---|---|
| Ruff lint / format | All checks passed; 113 files formatted |
| Bandit (backend, scripts, archival_core) | 0 issues (exit 0) |
| pip-audit (runtime requirements) | No known vulnerabilities |
| Pytest | **145 passed, 0 failed** (94 unit, 28 integration, 23 Playwright E2E); coverage 84% (`backend/app` + `archival_core` measured paths) |
| Docker stack | db, migrate (exit 0 → `0002_domain`), api (healthy), worker (heartbeat ok) |
| Memory (idle, after experiment) | api 166 MiB, worker 188 MiB (limit 1.5 GB), db 94 MiB |
| Browser rehearsal (Playwright script against the Docker stack) | UI demo generation 17.7 s; burst → recommendation re-evaluated TRANSITION:GLACIER → KEEP:STANDARD (trigger event); approval → SIMULATED transition recorded; policy preview; results page; 0 console errors |
| Experiment `6a5d6a8f…` | Succeeded in 168 s. Ranking A3 < B5 < A2 ≈ A1 < B4 < B2 < B3 < B1 (see DEMO_RESULTS, including the negative finding that A3 beat B5) |

## Key implementation facts

- `archival_core/` is pure and shared by the app (`services/intelligence.py`) and the replay (`archival_core/replay.py`).
- Migration `0002_domain` adds: datasets, policies, storage_objects, access_events (unique source + source_event_id), model_versions, object_forecasts, recommendations, migration_operations, simulator_state, experiments.
- Worker handlers: `dataset.generate_demo`, `model.train`, `recommendations.generate`, `object.reevaluate`, `experiment.run`. Background threads run the simulator tick (1 s) and restore completion (5 s).
- Model artifacts are joblib files in the `archivaliq-artifacts` volume, with SHA-256 recorded and checked before loading.
- History is 180 days by default, because purged chronological splits with a 30-day target need at least 145 days.

## Known issues

See `docs/KNOWN_LIMITATIONS.md`. Most important:

- no authentication (labelled demo actor);
- pricing not verified;
- synthetic data only;
- the Policy Shield ablation was uninformative on the evaluation workloads;
- the experiment `code_commit` is "unknown" inside Docker.

## Open dependencies

OD-1 secondary paper · OD-2 Dropbox permission (email not sent) · OD-3 IBM COS manual check · OD-4 AWS account and budget · OD-5 deadlines and roles · OD-6 Terraform.
