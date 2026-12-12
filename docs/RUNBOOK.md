# Runbook

Operational procedures. Commands assume the repository root and Docker Compose.

## 1. Start, stop and status

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f api worker
docker compose stop            # keep data
docker compose down            # remove containers; the named volume (data) is kept
```

`docker compose down -v` **deletes the database volume**. Do not use it without confirming that the data can be discarded.

## 2. Health checks

```powershell
curl.exe -s http://127.0.0.1:8000/api/v1/health/live
curl.exe -s -i http://127.0.0.1:8000/api/v1/health/ready
```

| Symptom | Likely cause | Action |
|---|---|---|
| `ready` returns 503 with `database: unavailable` | `db` not running, or wrong `DATABASE_URL` or password | `docker compose ps db`; `docker compose logs db`; check `.env` |
| `migrations: pending` | `migrate` did not run or failed | `docker compose logs migrate`; `docker compose run --rm migrate` |
| `worker: missing` | Worker never started | `docker compose logs worker` |
| `worker: stale` | Worker crashed, hung or cannot reach the database | `docker compose restart worker`; check logs for the last heartbeat error |
| API container unhealthy | Process crashed at startup (often configuration validation) | `docker compose logs api`. Validation errors name the offending setting. |

## 3. Database migrations

```powershell
docker compose run --rm migrate                                         # upgrade head
docker compose run --rm migrate alembic -c backend/alembic.ini current
docker compose run --rm migrate alembic -c backend/alembic.ini downgrade -1   # only on disposable databases
```

Back up before running any migration against a non-disposable database:

```powershell
docker compose exec db pg_dump -U archivaliq -d archivaliq -Fc -f /tmp/backup.dump
docker compose cp db:/tmp/backup.dump ./backup-$(Get-Date -Format yyyyMMddHHmm).dump
```

## 4. Restore a backup (disposable or recovery scenario)

```powershell
docker compose cp ./backup.dump db:/tmp/backup.dump
docker compose exec db pg_restore -U archivaliq -d archivaliq --clean --if-exists /tmp/backup.dump
```

## 5. Job queue

- Inspect: `GET /api/v1/health/ready` shows counts under `job_queue`.
- Stuck jobs: locks older than the lock timeout are reclaimed automatically by the next worker poll.
- Dead jobs (`status='dead'`) need investigation. Re-queueing is an administrator action (spec 06).

## 6. Incident: suspected secret exposure

1. Rotate the secret immediately: the database password, Cognito client secret or AWS role session.
2. Remove it from history only with explicit approval, because a history rewrite needs a force push.
3. Record the incident in `docs/MEMORY.md`.

## 7. AWS cleanup

See `docs/AWS_SETUP.md` §6.
