# Security

Security requirement IDs (`SEC-*`) are defined in `docs/SRS.md` §6. This document holds the threat model, the controls and their implementation status.

## 1. Assets

| Asset | Sensitivity |
|---|---|
| AWS credentials and IAM roles | Critical: they allow cloud mutation |
| S3 objects in allowlisted buckets | High (integrity and availability) |
| User accounts, sessions, roles | High |
| Policies, approvals, audit log | High (integrity, non-repudiation) |
| Database credentials | High |
| Experiment results | Medium (research integrity) |
| Third-party datasets | Medium (licensing obligations) |

## 2. Trust boundaries

1. Browser ↔ API (untrusted input, session cookies).
2. API/worker ↔ PostgreSQL.
3. Worker ↔ SQS/EventBridge. Event payloads are untrusted until validated.
4. API/worker ↔ AWS APIs (credentials, mutations).
5. Operator ↔ host (SSH or SSM, Docker, `.env`).
6. Dataset files ↔ import pipeline (untrusted files).

## 3. Threat model (STRIDE)

| # | Threat | Boundary | Control | Req | Status |
|---|---|---|---|---|---|
| T1 | Spoofed user or session theft | 1 | Argon2id, opaque server-side sessions, `HttpOnly; Secure; SameSite=Strict`, Cognito PKCE | FR-AUTH-001 | Spec 06 |
| T2 | Broken access control (viewer performs admin action) | 1 | Server-side `require_role`; route-matrix tests | SEC-AUTHZ-001 | Spec 06 |
| T3 | CSRF on state-changing requests | 1 | CSRF token plus `SameSite=Strict` | SEC-CSRF-001 | Spec 06 |
| T4 | XSS via object keys or metadata | 1 | Strict CSP, `textContent` rendering, no inline script | SEC-XSS-001, SEC-HDR-001 | **CSP and headers done (spec 01)**; rendering rule enforced in review |
| T5 | SQL injection via filters | 2 | SQLAlchemy parameterisation; allowlisted sort fields | SEC-INJ-001 | Ongoing |
| T6 | Unauthorized cloud mutation | 4 | Mutations off by default; live mode only; per-operation approval; revalidation; allowlisted buckets; separate execution role | FR-EXEC-001/003, SEC-CFG-002 | **Config guard done (spec 01)**; execution in spec 08 |
| T7 | Credential exposure in Git or logs | 5 | `.gitignore`, gitleaks in CI, log redaction, no static keys in production | SEC-SECRET-001, SEC-CFG-003 | **Done (spec 01)** |
| T8 | Forged or replayed events | 3 | Schema validation, dedup unique constraint, SQS queue policy restricted to the EventBridge rule ARN | FR-EVT-002/003 | Spec 07 |
| T9 | Resource exhaustion (large lists, uploads, experiments) | 1, 6 | Page-size caps, upload size limits, rate limits, job concurrency limits | SEC-RATE-001, SEC-UPLOAD-001 | Spec 06/09 |
| T10 | Malicious model artifact (pickle RCE) | 6 | Checksum-verified registry; no external artifacts | SEC-ART-001 | Spec 03 |
| T11 | Malicious dataset file (path traversal, zip bomb) | 6 | Filename sanitisation, extraction size and ratio limits, storage outside the web root | SEC-UPLOAD-001 | Spec 02 |
| T12 | Audit tampering | 2 | Append-only via the application (no update or delete paths); a DB role without UPDATE/DELETE on `audit_logs` in deployment | FR-AUD-001/002 | Partial: table done (spec 01); DB grants in spec 12 |
| T13 | Information leakage in errors | 1 | Generic error envelope; stack traces only in server logs | ERR-001 | **Done for health routes**; global handler in spec 06 |
| T14 | Clickjacking | 1 | `frame-ancestors 'none'`, `X-Frame-Options: DENY` | SEC-HDR-001 | **Done (spec 01)** |
| T15 | Unsafe local defaults reaching production | 5 | Startup validation (SEC-CFG-001..003) | SEC-CFG-* | **Done (spec 01)** |
| T16 | Public S3 exposure | 4 | Block Public Access, bucket policies denying non-TLS access | SEC-S3-001 | Spec 12 |

## 4. Configuration safety rules (implemented in `backend/app/config.py`)

- `OPERATING_MODE=live` requires `AUTH_PROVIDER=cognito`, `COGNITO_USER_POOL_ID`, `COGNITO_APP_CLIENT_ID`, `COGNITO_DOMAIN` and a non-empty `AWS_ALLOWED_BUCKETS`.
- `CLOUD_MUTATIONS_ENABLED=true` requires `OPERATING_MODE=live`.
- `APP_ENV` of `staging` or `production` requires `ALLOW_DEV_ACCOUNTS=false`, `AUTH_PROVIDER=cognito` and `ENFORCE_HTTPS=true`. It also requires that `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` are absent from the environment, because role credentials must be used.
- `ALLOW_DEV_ACCOUNTS=true` is allowed only when `APP_ENV` is `local` or `test`.

## 5. HTTP security headers (implemented)

These headers are sent on every response by `SecurityHeadersMiddleware`:

- `Content-Security-Policy` (see ADR-008)
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: no-referrer`
- `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`
- `Cross-Origin-Opener-Policy: same-origin`
- `Cross-Origin-Resource-Policy: same-origin`
- `Strict-Transport-Security: max-age=31536000; includeSubDomains`, only when `ENFORCE_HTTPS=true`
- `Cache-Control: no-store` on `/api/` responses

## 6. Secrets handling

- Local secrets go in `.env` (git-ignored). `.env.example` contains placeholders only.
- Deployed secrets come from SSM Parameter Store SecureString or Secrets Manager, chosen in spec 12 with a cost note. They are injected as environment variables at container start.
- The `DATABASE_URL` setting is a `SecretStr`, so it never appears in `repr()` or logs. The JSON log formatter also redacts keys matching `password|secret|token|key|authorization|cookie|database_url`.

## 7. IAM plan (summary; the full plan is submitted for approval before spec 07)

- `archivaliq-readonly` role: `s3:ListBucket`, `s3:GetBucketLocation`, `s3:GetBucketVersioning`, `s3:GetObjectAttributes`, `s3:GetObjectTagging`, `s3:GetObjectRetention`, `s3:GetObjectLegalHold` and `s3:ListBucketVersions` on allowlisted ARNs only; plus `sqs:ReceiveMessage`/`DeleteMessage`/`GetQueueAttributes` on the project queue.
- `archivaliq-executor` role, assumed only for an approved operation: `s3:GetObject`, `s3:PutObject` (copy-in-place), `s3:RestoreObject` and `s3:GetObjectVersion` on the test bucket ARN. No `s3:DeleteObject`.

## 8. Security verification per slice

Each slice runs `ruff`, `bandit -r backend`, `pip-audit` and a secret scan of the working tree, plus tests for its SEC IDs. Results are recorded in `docs/MEMORY.md`.

## 9. Reporting

Security issues found during development are logged in `docs/MEMORY.md` under *Known issues* with a SEC reference until fixed.
