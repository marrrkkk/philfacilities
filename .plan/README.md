# Plans

Working plans for this repository. Each folder is self-contained and starts with a `README.md`.

| Plan | Status | Entry point |
|---|---|---|
| Monorepo reset | Executed 2026-12-02 | [monorepo-reset/README.md](monorepo-reset/README.md) |
| API performance | Executed 2026-12-03 | [api-performance/README.md](api-performance/README.md) |
| Data integrity, corrections, campus hierarchy | Phases 0–4 complete 2026-12-03 | [data-integrity/README.md](data-integrity/README.md) |

The monorepo reset has a copy-paste driving prompt at
[monorepo-reset/MASTER_PROMPT.md](monorepo-reset/MASTER_PROMPT.md). It links every supporting
document and every phase plan.

The API performance plan starts with the measured research report in
`var/reports/api-performance-research-2026-12-03.md` (gitignored) and turns it into six
reviewable phases: baseline, search, geospatial, projections, serialization/detail, and
rollout. Its copy-paste driving prompt is
[api-performance/MASTER_PROMPT.md](api-performance/MASTER_PROMPT.md).

The data integrity plan measures provenance, accuracy, duplication, and coverage; makes reviewed
corrections and campus manifests replayable under `data/curated/`; and finishes the UPLB campus as
the first slice before scaling campus discovery. It starts with
[data-integrity/README.md](data-integrity/README.md) and its copy-paste driving prompt is
[data-integrity/MASTER_PROMPT.md](data-integrity/MASTER_PROMPT.md). Generated evidence belongs in
`var/reports/data-integrity/`, not in `docs/`.
