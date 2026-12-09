# API performance plan

> **Status**: Executed 2026-12-03 on branch `perf/api-read-path` (commits start at `db50ddb`).
> All Phase 0–5 gates passed; one `/within sort=none` target waived with measured evidence.
> **Evidence**: [2026-12-03-api-performance](../../docs/operations/evidence/2026-12-03-api-performance/README.md);
> ADRs [0014](../../docs/decisions/0014-api-read-performance-search.md) and [0015](../../docs/decisions/0015-api-read-projections.md).
> **Baseline evidence**: `var/reports/api-performance-research-2026-12-03.md`
> and its JSON companion. Generated reports are gitignored; copy the durable subset to
> `docs/operations/evidence/` in Phase 0.
> **Scope**: the read API in `apps/api/` and the read-side projections it depends on.
> **Non-goal**: a `/v2`, a response-shape rewrite, an external search service, or a new
> source-acquisition pipeline.

## Objective

Make the read API fast enough that the database is not the reason a page or a typeahead
feels slow, without weakening the publication gate, provenance, or the `/v1` contract.

The research found that the slow paths are concentrated, not diffuse:

- trigram searches scan candidates at the default 0.3 threshold and then discard everything
  below 0.55;
- relevance search evaluates the same six-branch scored `UNION ALL` twice (count + page);
- typeahead runs the entire relevance plan to return a few names;
- filtered facility lists lack a matching index;
- map clustering scans every current location per request;
- `/within` sorts every match by `updated_at` before applying the limit;
- `/statistics`, `/coverage`, and `/quality/summary` rescan large tables per request, and
  `as_of=now()` defeats their ETags;
- `/nearby` sorts by exact distance instead of using a KNN index scan;
- detail re-queries data it already loaded;
- `conditional_json` encodes every payload twice.

## Success measures

Targets are for the local 248k-facility database, serial requests over loopback, measured
with `just benchmark-api --samples 20 --json`. Production targets must be re-derived from
the deployment's baseline.

| Endpoint | Baseline p50/p95 (ms) | Target p95 | Main change |
|---|---:|---:|---|
| `/v1/search/suggest` | 565 / 798 | ≤ 150 | threshold + name-first lookup |
| `/v1/facilities?q=...&sort=relevance` | 939 / 997 | ≤ 400 | threshold + single-pass count |
| `/v1/facilities?type=school` | 443 (filtered) | ≤ 250 | partial feed index |
| `/v1/facilities/map` (national) | 1,200–3,600 | ≤ 300 | pre-aggregated cells |
| `/v1/facilities/within` | 694 / 1,033 | ≤ 300 | unordered / numeric fast path |
| `/v1/facilities/nearby` | ~394 SQL | ≤ 150 | KNN index scan |
| `/v1/statistics` | 969 / 1,053 | ≤ 200 | materialized view + stable `as_of` |
| `/v1/coverage` | ~1,900 warm | ≤ 300 | projection or one-pass aggregation |
| `/v1/quality/summary` | ~1,000 warm | ≤ 300 | one-pass counts + stable `as_of` |
| `/v1/facilities/{id}` | 97 / 121 | ≤ 80 | remove duplicate loaders |
| `/v1/sources` | 61 / 110 | ≤ 60 | single JSON encode |

Baseline numbers were collected under heavy unrelated host load; treat them as directional.
The acceptance gate is a repeated relative comparison on the same host, plus query plans and
buffer counts. Do not tune to a single sample.

## Guardrails

These are not negotiable and apply to every phase:

1. **Publication gate.** Every read uses `public_facility_index_filter()` or
   `public_source_record_condition()`; no projection may expose internal or restricted rows.
2. **Source truth.** Do not rewrite source values, raw payloads, or release records. This plan
   adds read-side indexes and projections only.
3. **Missing stays missing.** Do not convert absent values into zero, `false`, empty truth, or
   "closed" in projections or API responses.
4. **OpenAPI is the contract.** Any parameter or response change requires
   `just openapi-export`, `just typegen`, and the contract tests.
5. **No breaking `/v1` change.** New parameters are additive and default to existing behavior.
   Clients opt into faster paths; the API does not silently reorder a documented response.
6. **Tests and docs in the same change.** Follow `AGENTS.md` and
   [`docs/testing.md`](../../docs/testing.md).
7. **One phase, one reviewable change set.** Do not mix a migration, a query rewrite, and a
   client change in one commit.
8. **Generated evidence goes to `var/reports/`; durable evidence goes to
   `docs/operations/evidence/`.** Never write generated reports into `docs/` prose.

## Documents

| Document | What it answers |
|---|---|
| [MASTER_PROMPT.md](MASTER_PROMPT.md) | Copy-paste driving prompt with the execution loop, gates, and stop conditions |
| [01-baseline.md](01-baseline.md) | What is slow now, with measured evidence and exact code locations |
| [02-design.md](02-design.md) | Target query shapes, indexes, projections, refresh flow, and contract decisions |
| [03-implementation-plan.md](03-implementation-plan.md) | Phase sequence, files, migrations, commit boundaries, rollout |
| [04-verification.md](04-verification.md) | Benchmarks, tests, acceptance thresholds, evidence capture |
| [05-risk-register.md](05-risk-register.md) | Risks, mitigations, rollback, open decisions |
| [plans/phase-0-baseline.md](plans/phase-0-baseline.md) | Freeze the baseline and make performance measurable |
| [plans/phase-1-search.md](plans/phase-1-search.md) | Threshold, single-pass count, suggest rewrite |
| [plans/phase-2-geo-indexes.md](plans/phase-2-geo-indexes.md) | Partial feed index, `/within`, `/nearby`, map cells |
| [plans/phase-3-projections.md](plans/phase-3-projections.md) | Statistics/coverage projections, stable `as_of`, ETags |
| [plans/phase-4-serialization-detail.md](plans/phase-4-serialization-detail.md) | JSON encoding, detail dedupe, index hygiene |
| [plans/phase-5-rollout.md](plans/phase-5-rollout.md) | Docs, full verification, canary, close-out |

## Phase sequence

| Phase | Goal | Exit gate | Depends on |
|---|---|---|---|
| 0 | Reproducible baseline and benchmark coverage | Baseline JSON, plans, settings, and scenarios recorded | none |
| 1 | Search and suggest stop over-scanning | Golden queries pass; suggest/search p95 targets hit | 0 |
| 2 | Indexes and geospatial paths | Hot plans use the intended index; map/nearby/within targets hit | 0 |
| 3 | Aggregate projections and caching | Projections reconcile with live queries; conditional requests return 304 | 0 |
| 4 | Serialization, detail, index hygiene | Response bytes unchanged; detail statement count reduced | 1–3 |
| 5 | Docs, full verification, rollout | Full suite + benchmark + evidence; rollback rehearsed | 1–4 |

Phases 1–3 are independent after Phase 0 and may run in parallel only if they touch disjoint
files. Phase 4 depends on the query shapes from Phases 1–3. Phase 5 is the only phase allowed
to close the plan.

## Working-tree note

The checkout was already dirty when this plan was written, including `AGENTS.md`,
`apps/api/philfacilities_api/main.py`, `middleware.py`, `docs/api.md`, and website files.
Re-read every file before editing it. Do not overwrite uncommitted user work from a stale
base. Phase 0 must checkpoint or explicitly account for the dirty tree before any migration
or query rewrite.

## Definition of done

- All Phase 0–5 exit gates pass.
- `just check`, `uv run pytest --require-integration`, `just openapi-export`, `just typegen`,
  and `just benchmark-api --samples 20 --json` pass with the targets above.
- Every new materialized view has a unique index, a refresh hook, a fallback when absent, and
  a reconciliation test against the live query.
- Every new index has a measured before/after plan and a rollback statement.
- `/v1` remains backward compatible: no removed parameter, no changed default ordering, no
  removed response field.
- `docs/api.md`, `docs/data-model.md`, `docs/ingestion.md`, `docs/operations.md`,
  `docs/testing.md`, and a new ADR describe the final behavior.
- Dated evidence is under `docs/operations/evidence/`; no generated report is committed under
  `docs/` prose.
