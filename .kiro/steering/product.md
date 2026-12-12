---
inclusion: always
---

# Product context: ArchivalIQ

- ArchivalIQ recommends and, with administrator approval, executes S3 storage-class transitions and restores. It uses calibrated access forecasts, an expected-total-cost model and a deterministic policy shield.
- It is also a reproducible research framework. The same `archival_core` decision code runs in the live system and in the simulator or digital twin.
- Users: Administrator (full control) and Viewer (read only). The worker is a system principal that never approves its own proposed operations.
- Operating modes: `local` (sample and synthetic data, no AWS), `research` (historical datasets, no AWS), `live` (allowlisted AWS; mutations off by default).
- Outcomes: `KEEP`, `DEFER`, `TRANSITION`, `BLOCKED`. Never force a transition. When unsure, defer or keep.
- The seven capabilities (PRD §5) are proposed engineering contributions, not proven novelty.
- Sources of truth: requirement IDs in `docs/SRS.md`; progress in `TASKS.md`; decisions in `docs/DECISIONS.md`.
- Every console page must be functional before it appears in navigation. No fake statistics.
