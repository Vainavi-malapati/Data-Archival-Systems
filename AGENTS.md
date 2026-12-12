# AGENTS.md

Instructions for AI coding agents working in this repository.

## Read first

1. `docs/RULES.md`: authoritative development rules.
2. `TASKS.md` and `docs/MEMORY.md`: current state and next task.
3. The active spec in `.kiro/specs/<id>/`.
4. `docs/ARCHITECTURE.md` and `docs/SRS.md` for the requirements a task touches.

Kiro loads `.kiro/steering/*.md` automatically. Those files summarise the rules above.

## Non-negotiables

- Run `git rev-parse --show-toplevel` before every Git command. It must be this repository. Work on a feature branch. Never push, merge or rewrite history without approval.
- Use only the approved stack. No frontend frameworks, TypeScript or Tailwind. Python 3.12.
- `archival_core` stays pure (no FastAPI, SQLAlchemy or Boto3).
- Never fabricate data, prices, metrics, test results or AWS outcomes. Label provenance.
- No billable AWS actions, Terraform apply, CloudTrail data events or S3 mutations without explicit approval.
- No secrets in code, logs or Git.
- Tests must actually run before you report them. Do not weaken tests or security checks.

## Workflow

READ → PLAN → IMPLEMENT → TEST → REVIEW → FIX → VERIFY → COMMIT → DOCUMENT.

After each slice, update `TASKS.md`, `docs/MEMORY.md` and `docs/TRACEABILITY.md`.

## Commands

See the "Developer setup and tests" section of `README.md`.
