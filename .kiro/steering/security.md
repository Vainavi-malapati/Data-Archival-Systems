---
inclusion: always
---

# Security rules

- Never write secrets (AWS keys, passwords, tokens, database credentials, certificates) into code, docs, logs, tests or Git. `.env` is local only. `.env.example` holds placeholders.
- No billable AWS resources, `terraform apply`, CloudTrail data events, S3 uploads or storage-class changes without explicit user approval in the conversation.
- Cloud mutations require live mode, `CLOUD_MUTATIONS_ENABLED=true`, per-operation administrator approval and revalidation of the object state. Never delete objects.
- Enforce authorisation on the backend for every protected route. Fail closed when policy or configuration information is missing.
- Use SQLAlchemy parameterised queries only. Allowlist sort and filter fields.
- In the frontend, render dynamic data with `textContent` or attribute setters. Never use `innerHTML` with dynamic values. No inline scripts.
- Keep the security headers and CSP (`docs/SECURITY.md` §5). Do not relax them to make something work. Fix the code instead.
- Load only checksum-verified model artifacts produced by our own pipeline.
- Run `git rev-parse --show-toplevel` before Git operations. Never operate from the home directory.
