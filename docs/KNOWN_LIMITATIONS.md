# Known Limitations (honest status for the demonstration)

## Data and research

- **All data is synthetic.** It comes from the seeded generator `archival_core/workload.py`. No real enterprise data or AWS telemetry is used.
- **Dropbox traces (base paper) are not used.** Their licence is unresolved, and the draft permission email has not been sent (`docs/DATASET_CATALOG.md`).
- **IBM COS traces are not used.** They have not been manually verified or downloaded.
- **The base-paper strategy (Motta et al., 2026) is not reproduced.** No reproduction is claimed.
- **Pricing is a demonstration assumption** (`verified = false`). The prices have the right order of magnitude but are not verified current ap-south-1 AWS prices. Results are simulated estimates.
- **Experiments use only 3 seeds**, with no significance testing. Small differences between strategies, for example B4 vs B5, are inconclusive.
- **Negative results** (heuristic forecast cheaper than ML; cooldown and Policy Shield ablations showing little or no effect) are recorded in `docs/DEMO_RESULTS.md`.
- **The uncertainty method is provisional** (the spread of the Random Forest trees' predictions). The secondary TKDE paper has not been reviewed.
- **The replay models accesses as whole-object GETs** at daily resolution. One restore per access day, with restored copies kept 2 days. These are simplifying assumptions.
- **Unexpected archived accesses** counts every access served from GLACIER, including accesses that occur after an event-driven decision to move the object back.

## Product

- **Local authentication only.** Email and password with Argon2id hashing and signed session cookies (8 h). Registration creates read-only viewers immediately (synthetic demo data only). Email addresses are not verified. Password-reset email needs operator-supplied SMTP settings; without them an administrator issues a one-time link from User management (30 minutes, single use). The guest demo uses one shared read-only account. Rate limits are in memory and reset when the API restarts. Cognito is not implemented. The administrator can still reset their own password with `scripts\demo.ps1 -AdminEmail <email> -ResetPassword`. Sessions are invalidated by a password change or by rotating `SESSION_SECRET`.
- **Public access goes through a Cloudflare Quick Tunnel** (free, no SLA). The URL changes on each restart, and the site is down whenever the laptop sleeps. HSTS is not sent, because `ENFORCE_HTTPS` stays false for localhost use.
- **Zero-cost constraint:** nothing is deployed on AWS. The existing `default` AWS CLI profile was detected; no `archivaliq` profile exists. No AWS API was called.
- **No AWS integration.** All migrations and restores are **SIMULATED** database updates. Restores are time-compressed to 30 s; AWS standard retrieval takes 3–5 hours.
- **Single worker.** A running experiment (about 3 minutes) delays event-triggered re-evaluation jobs. The simulator thread keeps generating events during that time.
- **The newest dataset is the active dataset**, with no dataset switcher. Policies are global.
- **Planned pages are not built:** login, settings and a dedicated digital-twin page. The replay engine serves as the digital twin for experiments, and policy what-if preview is available.
- **Unhandled 500 responses** lack the security headers (scheduled hardening).
- **Inside Docker the experiment `code_commit` is recorded as unknown**, because `.git` is not copied into the image. The commit is recorded in `docs/MEMORY.md` instead.

## Deferred (P2, future work)

Public cloud deployment, Cognito, live AWS read and execution, CloudTrail/EventBridge/SQS ingestion, real-world datasets, multi-tenancy, scalability testing and paper submission.
