# Deployment

## 1. Environments

| Environment | Where | Config source | Auth | AWS |
|---|---|---|---|---|
| `local` | Developer machine, Docker Compose | `.env` (from `.env.example`) | Local | None |
| `test` | CI (GitHub Actions) | Workflow env plus service container | Local | None (moto) |
| `staging` | EC2 + Docker Compose (spec 12) | SSM Parameter Store / Secrets Manager | Cognito | Test bucket only |
| `production` | EC2 + Docker Compose (spec 14) | As staging | Cognito | Allowlisted buckets |

No deployment happens until staging acceptance tests pass **and** the user approves.

## 2. Local deployment (implemented)

```powershell
Copy-Item .env.example .env      # then set POSTGRES_PASSWORD and DATABASE_URL to a locally generated value
docker compose up --build -d     # db → migrate (one-shot) → api + worker
docker compose ps
```

The console is at http://127.0.0.1:8000/. Ports bind to `127.0.0.1` only.

Services:

| Service | Image | Role |
|---|---|---|
| `db` | `postgres:16-alpine` | Database with a named volume `archivaliq-pgdata` |
| `migrate` | `archivaliq-app` | Runs `alembic upgrade head` once, then exits |
| `api` | `archivaliq-app` | `uvicorn app.main:app` as a non-root user. Its healthcheck uses `/api/v1/health/live`. |
| `worker` | `archivaliq-app` | `python -m app.worker` |

## 3. Target staging and production topology (spec 12)

- A single EC2 instance. The size will be chosen from load-test results and the cost estimate.
- Docker Compose services: a reverse proxy with TLS (choice recorded in an ADR in spec 12), `api`, `worker` and `db`.
- Backups: nightly `pg_dump` to an encrypted, versioned S3 bucket with lifecycle expiry. A restore drill is documented in `docs/RUNBOOK.md`.
- Monitoring: the CloudWatch agent collects container logs and host metrics. Alarms cover readiness failure, worker staleness, DLQ depth and disk usage.
- Infrastructure is managed by Terraform (`infrastructure/terraform/envs/{staging,prod}`) with remote state. `terraform apply` requires approval each time.

### Limitations of a single server

- No high availability. An instance or AZ failure causes downtime until it is restored from backups and the AMI.
- The database shares the host with the application. Disk and CPU contention is possible.
- Vertical scaling only. Zero-downtime deploys are not guaranteed.
- Recovery objectives depend on the backup interval. They will be documented in spec 12.

## 4. CI/CD (GitHub Actions)

- `ci.yml` (implemented): Ruff lint and format check, bandit, pip-audit, gitleaks, pytest (unit, integration and E2E against a PostgreSQL 16 service), and a Docker image build.
- `deploy.yml` (spec 12): manual `workflow_dispatch` only, protected environment with required reviewers, deploys a tagged image to staging.
