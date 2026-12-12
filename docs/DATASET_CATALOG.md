# Dataset Catalog

This catalog records candidate datasets, what has been **verified** (with date and method), what remains **unverified**, and the licensing status. A dataset can be imported for research only after its licence status is `CLEARED` (FR-DATA-007, ADR-007).

Last updated: 2026-12-12.

## Summary

| ID | Dataset | Provenance | Resolution | Licence status | Role |
|---|---|---|---|---|---|
| DS-01 | Dropbox namespace access traces (Motta et al.) | HISTORICAL | Weekly aggregate | **BLOCKED: no licence** | Base-paper reproduction |
| DS-02 | `dropboxCollectedData/eval.zip` | HISTORICAL | Unknown (not yet inspected) | **BLOCKED: no licence** | Possible supplementary data |
| DS-03 | IBM Cloud Object Storage traces (SNIA IOTTA) | HISTORICAL | Per request (reported) | **PENDING manual verification** | Preferred independent dataset |
| DS-04 | Twitter cache traces | HISTORICAL | Per request | CC-BY (verified) | Fallback or supplementary |
| DS-05 | ArchivalIQ synthetic workloads | SYNTHETIC | Configurable | Project-owned (MIT) | Development, tests, controlled experiments |
| DS-06 | Controlled AWS measurements | LIVE_AWS | Per event | Project-owned | Live validation (after approval) |

## DS-01: Dropbox namespace access traces

- **Source:** https://github.com/FlavioAAMotta/multi-class, directory `data/`. Used by Motta et al. (2026), §4.1.
- **Verified 2026-12-12** (GitHub API and raw file inspection):
  - Files `access_Pop{N}.txt`, `access_Pop{N}_minus_one.txt`, `vol_bytes_Pop{N}.txt`, `target_Pop{N}.txt` and `nsJanelas_Pop{N}.txt`. The README lists populations 1–4.
  - Reported sizes: `access_Pop1.txt` 903,599 B; `access_Pop1_minus_one.txt` 1,033,287 B; `access_Pop2.txt` 513,437 B; `access_Pop2_minus_one.txt` 613,058 B; `access_Pop3.txt` 7,851 B.
  - `access_Pop3.txt` is whitespace-separated. Its header is `NameSpace` followed by week columns `39_2013 … 17_2014` (32 weeks). It has rows for namespace IDs 0–100 with integer weekly access counts.
- **From the paper (not independently counted):** Pop1 has 49,270 objects (68.8% Cold, 9.8% Warm, 21.4% Hot); Pop2 has 35,298 objects (73.2% Cold, 7.5% Warm, 19.4% Hot).
- **Licence:** the repository has no licence file (GitHub API `license: null`). The paper's data-availability statement says the data is openly available, but that does not grant redistribution or reuse rights.
- **Limitations:**
  - Weekly resolution only, with no per-event timestamps.
  - Rows are namespaces, not individual objects (the namespace-as-object assumption, ADR-011).
  - No storage class, creation time or object metadata.
  - The meanings of `_minus_one`, `target_` and `nsJanelas_` must be confirmed. They may be derived artefacts.
  - Observation period is 2013–2014.
- **Suitability:** good for reproducing the base paper and for weekly-resolution forecasting. Not suitable for daily features or event-latency analysis.
- **Action:** blocked until permission is granted. Use the draft email below.

## DS-02: `dropboxCollectedData`

- **Source:** https://github.com/FlavioAAMotta/dropboxCollectedData. Associated with "Predicting Frequent-Infrequent Access of Objects in Tiered Cloud Storage Services".
- **Verified 2026-12-12:** contains `README.md` (209 B) and `eval.zip` (1,197,143 B). No licence (`license: null`). Last push 2024-03-01.
- **Unverified:** contents of `eval.zip`.
- **Action:** inspect it once permission is granted, and cover it in the same permission request.

## DS-03: IBM Cloud Object Storage traces (preferred independent dataset)

- **Source:** SNIA IOTTA Repository (key-value / object-store trace type), contributed by IBM.
- **Verified 2026-12-12 (via web search of secondary sources):**
  - IBM published object-storage traces from IBM Cloud and contributed them to SNIA (IBM blog, 2021; SNIA educational library talk "Evaluating Cache performance using cloud storage traces", 2021).
  - The traces were used in Eytan et al., "It's Time to Revisit LRU vs. FIFO", USENIX HotStorage 2020.
  - The SNIA IOTTA FAQ states that the SNIA Trace Data Files Download License permits use, and redistribution of the trace files, without restriction.
- **Blocker:** the IOTTA trace pages (`iotta.snia.org`, `snia1.fsl.cs.stonybrook.edu`) return a JavaScript bot-verification page, so I could not read them programmatically.
- **Unverified, to confirm manually in a browser:** the exact trace list and number of files, total download size, the record format (expected: timestamp, operation type, anonymised object ID, object size and optional byte range), whether a write or PUT operation is present, the observation period, and the full licence text.
- **Suitability (provisional):** per-object, timestamped object-storage requests match the problem far better than cache traces. They support daily, weekly and monthly features and event-driven replay. They contain no storage class, so the initial class is a documented simulation assumption.
- **Action:** a team member downloads one small trace manually and records the URL, licence text, size and SHA-256 hash. Then `scripts/datasets/` gets an adapter and a manifest (spec 02).

## DS-04: Twitter cache traces (fallback)

- **Source:** https://github.com/twitter/cache-trace (Yang, Yue and Vinayak, OSDI 2020).
- **Verified 2026-12-12:**
  - CC-BY licence.
  - 54 clusters collected in March 2020, one week long.
  - About 2.8 TB compressed (about 14 TB uncompressed), split into zstd files.
  - CSV columns: timestamp (s), anonymised key, key size, value size, client ID, operation, TTL.
  - Sample files are in the repository.
- **Limitations:** in-memory cache key-value workloads with short time scales and TTL semantics, not long-lived object storage. Archival decisions over days to months are only weakly represented within one week.
- **Action:** use only as a supplementary stress test. Use a documented subset, starting with the repository samples. **Never download the full dataset.** Attribution is required.

## DS-05: ArchivalIQ synthetic workloads

- **Generator:** `research/synthetic/` (spec 02). Seeded and configuration-driven.
- **Behaviours:** frequent, rare, periodic, bursty, gradually declining, sudden increase, newly created, regime change, and multiple size distributions.
- **Labelling:** `provenance=SYNTHETIC` in the manifest, the database, API responses and the UI. The manifest records the seed, the configuration hash and all generative assumptions.

## DS-06: Controlled AWS measurements

- Small harmless test objects in one allowlisted bucket, with controlled access scripts. Run only after cost approval (`docs/AWS_SETUP.md`).
- **Not** naturally occurring enterprise traffic. Reported separately (RES-009).

## Draft permission request (DS-01, DS-02). NOT SENT: requires user approval

> **To:** flavio.motta@ufv.br (corresponding author: saulo.moraes@ufjf.br)
> **Subject:** Permission to use the Dropbox access traces from "A multiclass cost–latency aware framework…" for an undergraduate capstone project
>
> Dear Dr. Motta and co-authors,
>
> We are final-year B.Tech Computer Science students at Mohan Babu University, Tirupati, India (Batch A11-1, supervised by Mrs. V. Jyothi). Our capstone project, "Adaptive Data Archival for Event-Driven Cloud Object Storage Using Access-Pattern Forecasting and Cost-Aware Policies", builds on your Computer Communications 2026 paper (doi:10.1016/j.comcom.2026.108437).
>
> Your repositories `FlavioAAMotta/multi-class` and `FlavioAAMotta/dropboxCollectedData` do not include a licence. We would like to ask for permission to:
>
> 1. download and use the Pop1–Pop4 access and volume files, and the contents of `eval.zip`, for non-commercial academic research and evaluation;
> 2. publish aggregate results, figures and derived statistics, with full citation of your work.
>
> We will not redistribute the raw files. Our repository will contain only a download script and checksums. We will independently re-implement your published method from the paper and will not copy your source code unless you grant a licence for it.
>
> We would also be grateful for a short clarification of the `_minus_one`, `target_` and `nsJanelas_` files, and of the time period and collection method of the traces.
>
> Thank you for making your work reproducible.
>
> Kind regards,
> Malapati Vainavi, on behalf of Batch A11-1
> Department of CSE, Mohan Babu University
