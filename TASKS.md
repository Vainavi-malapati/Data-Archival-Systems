# TASKS

This is the primary implementation progress tracker. Status: `[ ]` todo, `[~]` in progress, `[x]` done and verified, `[!]` blocked.

Execution order (ADR-009): 01 â†’ 02 â†’ 04 â†’ 03 â†’ 05 â†’ 06 â†’ 07 â†’ 08 â†’ 09 â†’ 10 â†’ 11 â†’ 12. Master-directive phase numbers are shown in brackets.

Effort is a rough estimate in team-days and will be re-estimated once team assignments are known.

## URGENT: Demonstration scope (2026-12-12, branch `feature/demo-p0`)

Status is verified by tests and the browser rehearsal (`docs/MEMORY.md`).

| ID | Feature | Status |
|---|---|---|
| P0-A | Synthetic workload generator, manifest, persistence, CSV import | [x] |
| P0-B | Object explorer and details with history chart | [x] |
| P0-C | Cost engine (3 classes, all components) and cost simulator | [x] (pricing is labelled demonstration assumptions) |
| P0-D | Policy Shield, Policy management with what-if preview | [x] |
| P0-E | Forecasting (baselines, LR, RF, count model), purged splits, calibration, metrics | [x] (uncertainty method provisional) |
| P0-F | Recommendation engine, decision receipts, Recommendations page | [x] |
| P0-G | Live event simulator through the real ingestion pipeline with re-evaluation | [x] |
| P0-H | Simulated migration with revalidation, audit, cooldown; simulated restore | [x] |
| P0-I | Professional frontend (13 pages, dashboard from backend data) | [x] |
| P0-J | Research replay B1–B5 plus ablations A1–A3 | [x] (base-paper strategy not reproduced) |
| P0-K | Figures (9 PNG) and CSV/JSON exports | [x] |
| P1 | Audit log page; demo start/reset script | [x] |
| P1 | Local authentication | [ ] deferred (all actions attributed to a labelled demo actor) |
| P2 | Cloud deployment, Cognito, live AWS, real datasets | [ ] deferred, see `docs/KNOWN_LIMITATIONS.md` |
## Milestones

| Milestone | Specs | Depends on | Effort | Exit criteria |
|---|---|---|---|---|
| M0 Planning [P0â€“P1] | n/a | n/a | n/a | Phase 1 quality gate passed |
| M1 Foundation [P2] | 01 | M0 | 3 | Spec 01 acceptance criteria verified (**done 2026-12-12**) |
| M2 Data and core engine [P3, P5] | 02, 04 | M1 | 10 | Synthetic ingestion working; cost and policy coverage â‰¥ 80% |
| M3 Intelligence [P4, P6] | 03, 05 | M2 | 12 | Forecasters evaluated on synthetic data; recommendations with receipts |
| M4 Console [P7] | 06 | M3 | 10 | Authenticated console with functional core pages |
| M5 AWS read-only [P8] | 07 | M4 + AWS approval | 8 | Sync and events from the test bucket (approved) |
| M6 Execution [P9] | 08 | M5 + approval | 6 | Approved transition and restore verified on the test bucket |
| M7 Research [P10â€“P11] | 09, 10 | M3 (+ dataset permission for historical runs) | 14 | Experiments, ablations and sensitivity analyses persisted, with figures |
| M8 Hardening and deploy [P12â€“P14] | 11, 12 | M6, M7 + approval | 10 | Staging QA passed; approved deployment |
| M9 Research artefacts [P15] | n/a | M7, M8 | 5 | Reproducibility package; viva documentation |

## Phase 1: Specifications

- [x] P1-01 README, AGENTS, TASKS, `.gitignore`, `.env.example`
- [x] P1-02 PRD, SRS (requirement IDs), ARCHITECTURE, DESIGN, RULES
- [x] P1-03 DECISIONS index and ADR-001..011
- [x] P1-04 SECURITY (threat model), TEST_PLAN, API_SPEC, DATA_DICTIONARY
- [x] P1-05 DATASET_CATALOG (with a draft permission email; **not sent**), RESEARCH_PLAN, EXPERIMENT_PROTOCOL
- [x] P1-06 AWS_SETUP (plan only), DEPLOYMENT, RUNBOOK, TRACEABILITY, MEMORY
- [x] P1-07 Kiro steering files
- [x] P1-08 Spec `01-project-foundation` (requirements, design, tasks)
- [x] P1-09 Phase 1 quality gate (see `docs/MEMORY.md`)

## Spec 01: Project foundation [P2]

Tracked in detail in `.kiro/specs/01-project-foundation/tasks.md`.

- [x] 01-1 Python project configuration and pinned dependencies
- [x] 01-2 Settings with safety validation
- [x] 01-3 Structured logging and request IDs
- [x] 01-4 Database layer and initial Alembic migration
- [x] 01-5 Job queue and worker with heartbeat
- [x] 01-6 Health and readiness services and APIs; security headers
- [x] 01-7 Frontend design system, shell, landing page and System Health page
- [x] 01-8 Docker and Docker Compose
- [x] 01-9 Automated tests (unit, integration, E2E)
- [x] 01-10 CI workflow
- [x] 01-11 Verification, documentation and commit

## Spec 02: Dataset ingestion [P3]

- [ ] Write the spec (requirements, design, tasks)
- [ ] Resolution-aware adapters (weekly aggregate, event trace, synthetic)
- [ ] Seeded synthetic workload generator (nine behaviours)
- [ ] Acquisition scripts with checksums and manifests (no download of blocked datasets)
- [ ] Validation utilities and quality report
- [ ] Objects, aggregates, events and manifests tables with provenance
- [!] DS-01/02 historical import: blocked on licence permission (OD-2)
- [!] DS-03 IBM COS trace: manual browser verification needed (OD-3)

## Spec 04: Cost and policy engine [P5]

- [ ] Write the spec
- [ ] Verify S3 prices for `ap-south-1` from official pages; create pricing v1 TOML with sources
- [ ] Cost components and expected-cost calculator (Decimal)
- [ ] Policy validators (10) with fail-closed behaviour
- [ ] Anti-thrashing controller
- [ ] Cost simulator API and page

## Spec 03: Features and forecasting [P4]

- [ ] Write the spec
- [!] Uncertainty design provisional: secondary paper not yet obtained (OD-1)
- [ ] Point-in-time features; label generation; leakage tests
- [ ] Forecasters, calibration, evaluation, model registry

## Specs 05â€“12

- [ ] 05 Recommendation workflow, decision receipts, explanations
- [ ] 06 Authentication (local and Cognito), RBAC, console pages, audit view
- [ ] 07 AWS read-only integration and event ingestion: **requires a cost estimate and approval first**
- [ ] 08 Approval, dry run, execution, restore, verification: **requires approval**
- [ ] 09 Digital twin, what-if simulation, research laboratory
- [ ] 10 Comparative experiments, ablations, sensitivity analyses, figures
- [ ] 11 Security review, performance, accessibility and E2E QA
- [ ] 12 Terraform, staging and production deployment: **requires approval**

## Open dependencies

| ID | Dependency | Blocks | Owner |
|---|---|---|---|
| OD-1 | Secondary paper R2 (TKDE) PDF | Final uncertainty design | Team |
| OD-2 | Dropbox data permission (draft email in DATASET_CATALOG) | Historical experiments on DS-01/02 | User to approve sending |
| OD-3 | IBM COS trace manual verification | DS-03 adapter validation | Team |
| OD-4 | AWS account type and budget | Specs 07, 08, 12 | User |
| OD-5 | Academic deadlines and team responsibilities | Milestone dates | User |
| OD-6 | Terraform installation | Spec 12 | Deferred |
