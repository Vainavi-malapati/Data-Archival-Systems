# Development Rules

These rules apply to every contributor, human or AI. Kiro steering files in `.kiro/steering/` summarise them for agents. This document is authoritative.

## 1. Workflow

- Follow **READ → PLAN → IMPLEMENT → TEST → REVIEW → FIX → VERIFY → COMMIT → DOCUMENT** for every task.
- Work one vertical slice (one Kiro spec task group) at a time. Never generate the whole product in one step.
- Before coding, read the relevant spec, `docs/ARCHITECTURE.md`, this file and the existing code.
- Do not advance past a failed critical acceptance criterion.

## 2. Git

- Run `git rev-parse --show-toplevel` before every Git operation. It must print the `Data-Archival-Systems` repository root. Never stage or commit from the Windows home directory.
- Work on feature branches (`feature/<spec-id>-<slug>`). Do not commit directly to `main`.
- Before committing: check `git status`, review the staged diff, run the relevant tests, scan for secrets, and confirm that no datasets or model artifacts are staged.
- Use Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `ci:`).
- Push, merge, force-push, history rewrites and branch deletion all require explicit approval.

## 3. Code

- Python 3.12 only. Format and lint with Ruff. Use type hints on public functions.
- `archival_core` is pure: no I/O, no FastAPI, SQLAlchemy or Boto3 imports. Its dependencies are injected.
- No duplicated decision logic between the simulator and the live system.
- Keep functions small. Do not modify unrelated files. No unrequested refactors.
- Database access goes through repositories using SQLAlchemy constructs. Never build SQL strings from input.
- All timestamps are timezone-aware UTC (`timestamptz`). Money is a `Decimal`, never a float, in the cost path.
- Every module has a docstring stating its responsibility.

## 4. Frontend

- HTML5, CSS3 and vanilla ES modules only. No frameworks, TypeScript, Tailwind or CDNs.
- Only `js/api/client.js` calls `fetch`.
- Render untrusted data with `textContent` and attribute setters. Never use `innerHTML` with dynamic data.
- No inline scripts or inline event handlers (the CSP forbids them).
- Every async region implements loading, empty, error and success states. Every visible control works.
- Follow `docs/DESIGN.md` tokens and components.

## 5. Data and research integrity

- Never fabricate datasets, prices, metrics, test outcomes or AWS results.
- Label provenance (`SAMPLE`, `SYNTHETIC`, `HISTORICAL`, `LIVE_AWS`) everywhere.
- Raw data is immutable and never committed. Use manifests and checksums.
- Do not copy unlicensed third-party code or redistribute unlicensed data.
- Preserve negative and inconclusive results.
- Every AWS price needs a source URL and retrieval date in `configs/pricing/`.

## 6. Security

- Secrets live in the environment or a secrets manager, never in code, logs or Git.
- Authorisation is enforced server-side on every protected route.
- Fail closed on missing policy or configuration information.
- No billable AWS resources, Terraform apply, CloudTrail data events or S3 mutations without explicit approval.

## 7. Testing

- Add tests with each feature. Run lint, security checks and tests before marking a task complete.
- Do not edit tests to hide failures. Do not disable security checks to make CI pass.
- Report only tests that actually ran.
- Mocks are allowed only at the AWS boundary (fake adapter or moto) and for UI error-state simulation. Each use is disclosed in the test docstring.

## 8. Documentation

- After each slice, update `TASKS.md`, `docs/MEMORY.md` and `docs/TRACEABILITY.md`, plus any other affected documents.
- Record significant technical decisions as ADRs in `docs/adr/`, indexed in `docs/DECISIONS.md`.
