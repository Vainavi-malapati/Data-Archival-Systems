---
inclusion: always
---

# Repository structure

```
backend/app/            FastAPI app (api/, services/, repositories/, db/, jobs/, worker/, middleware/, observability/)
backend/alembic/        migrations (one revision per schema change, reversible)
archival_core/          PURE domain logic: features, forecasting, uncertainty, cost, policy, optimizer, migration, explain
ml/                     training, evaluation, model registry
research/               dataset adapters, synthetic generator, simulator, baselines, experiments, figures
aws_adapter/            Boto3 ports and adapters (+ fake adapter)
frontend/               index.html, app/*.html, css/, js/{api,components,config,pages}/, vendor/
configs/                pricing/, policies/, experiments/
data/                   raw/ interim/ processed/ synthetic/ sample/ manifests/  (raw data never committed)
infrastructure/         docker/, terraform/
scripts/                operational and dataset scripts
tests/                  unit/ integration/ e2e/ live/
docs/                   documentation and adr/
.kiro/                  steering/ and specs/
```

Rules:

- Create a directory only when its first real module lands. No empty placeholder files.
- Only `frontend/js/api/client.js` calls `fetch`.
- API routers call services. Services call repositories, `archival_core` and adapters. `archival_core` imports none of them.
- Tests mirror the source layout. Integration and E2E tests require a disposable `*_test` database.
