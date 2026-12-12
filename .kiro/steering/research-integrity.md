---
inclusion: always
---

# Research integrity rules

- Never fabricate or adjust datasets, prices, metrics, model results, test outcomes or AWS measurements. If a value is unknown, say so.
- Every row, response and chart carries a provenance label: `SAMPLE`, `SYNTHETIC`, `HISTORICAL` or `LIVE_AWS`. Never present sample or simulated data as live.
- Raw data is immutable and git-ignored. Record source, licence, checksums and preprocessing in a manifest.
- Do not copy code from unlicensed repositories (for example `FlavioAAMotta/*`). Re-implement from the published paper and cite it. Do not redistribute unlicensed data (ADR-007).
- Respect source resolution. Never synthesise daily or hourly timestamps from weekly aggregates. List features that cannot be computed as unavailable.
- Prevent leakage: point-in-time features, chronological splits with a gap of at least the horizon, preprocessing fitted on training folds only, no test-set tuning.
- Treat baselines fairly: same workloads, prices, initial states and horizons; tune baselines on validation data too.
- Keep negative and inconclusive results. Report simulated costs separately from measured AWS results.
- Figures come only from persisted experiment runs and cite their run IDs.
- The secondary paper (TKDE 2026) has not been read. Do not describe its method.
