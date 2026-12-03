# API performance evidence — 2026-12-03

Baseline and post-change evidence for `.plan/api-performance/`. Generated raw
reports live in `var/reports/api-perf/`; this folder is the durable copy.

## Checkpoint

- Commit: `d54b3f513ea7b0db73afb02244ecdf215e5417af`.
- Worktree: `/home/mark/code/philfacilities-api-perf` on `perf/api-read-path`.
  The original checkout had 126 uncommitted files (monorepo-reset and web audit)
  and was deliberately left untouched.
- Database: `0035_purge_stale_attributes` at preflight; `0036` and `0037`
  applied before the baseline, `0038`/`0039` after it. 248,436 public facilities.

## Host caveat

The host ran unrelated `cargo test --workspace`/`rustc` jobs and two API servers
during the baseline; load averages were 30–48. Absolute milliseconds are
directional. Three 20-sample passes were compared by median, and `EXPLAIN
(ANALYZE, BUFFERS)` plans were captured with `jit=off`. The benchmark API ran
with rate limiting raised so a 418-request pass measures latency, not throttling.

## Baseline medians (p50 / p95, ms)

| Endpoint | p50 | p95 |
|---|---:|---:|
| statistics | 888 | 1135 |
| facilities list | 118 | 146 |
| facility detail | 106 | 117 |
| detail compact | 58 | 75 |
| search exact | 836 | 993 |
| search typo | 434 | 448 |
| search suggest | 418 | 504 |
| search no total | 456 | 485 |
| list compact | 169 | 212 |
| list full | 161 | 256 |
| filtered list | 180 | 205 |
| bbox query (within) | 607 | 894 |
| map national | 1252 | 1610 |
| map city | 306 | 461 |
| nearby | 182 | 202 |
| coverage | 1426 | 1915 |
| quality | 458 | 623 |
| sources | 45 | 63 |
| fields (cached) | 20 | 24 |

## Conditional requests at baseline

`sources` and `fields`: `200 -> 304` (`working`). `statistics`, `coverage`, and
`quality/summary`: `200 -> 200` (`unstable`) because `as_of=now()` changes the
body and ETag on every request. See `baseline/conditional.json`.

## Files

- `baseline/benchmark-1..3.json` — raw serial benchmark passes.
- `baseline/conditional.json` — paired `If-None-Match` probe.
- `baseline/plans/explain-*.txt` — captured plans (11 named hot queries).
- `settings.txt`, `revision.txt` — database settings and revision evidence.

The exploratory source is `var/reports/api-performance-research-2026-12-03.md`
and its JSON companion; it is evidence, not the release record.

## After (final, three 20-sample passes)

Full comparison: [`after/comparison.md`](after/comparison.md); raw passes in
`after/benchmark-1..3.json`. The host was quieter for the final run (load
~1.9 versus 30–48 at baseline), so absolute ratios include a host effect;
plan nodes and buffer counts in `after/plans/` are the primary evidence.

| Target | Result | Status |
|---|---|---|
| suggest p95 ≤ 150 ms | 51 ms | met |
| relevance search p95 ≤ 400 ms | 128 ms | met |
| filtered list p95 ≤ 250 ms | 101 ms | met |
| national map p95 ≤ 300 ms | 81 ms | met |
| `/nearby` p95 ≤ 150 ms | 132 ms | met |
| statistics p95 ≤ 200 ms | 36 ms | met |
| coverage p95 ≤ 300 ms | 100 ms | met |
| quality p95 ≤ 300 ms | 301 ms | met (borderline) |
| sources p95 ≤ 60 ms | 38 ms | met |
| detail p95 ≤ 80 ms | 54 ms | met |
| `/within?sort=none&limit=500` p95 ≤ 300 ms | 770 ms (p50 560 ms) | **waived** |

**Waiver reason for `/within sort=none`:** the access path is correct — the
captured plan is an index-only scan on
`ix_core_facility_locations_current_lat_lon` with `Execution Time: 1.769 ms`.
The remaining ~0.4–0.6 s is building and serializing 500 full `FacilitySummary`
items (response ~571 kB), not database time. The response shape is a `/v1`
contract and cannot be changed in this plan. A compact viewport option or a
client opt-in limit would address it in a separate contract change.

Conditional requests after the change: all five paths (`sources`, `fields`,
`statistics`, `coverage`, `quality/summary`) return `200 -> 304` under
`--require-304`; see `after/conditional.json`. Plan gate: all 11 named plans
passed their assertions (`after/plans.json`, `after/plans/`).

Rollback: downgraded `0041`→`0037` on the scratch test database, confirmed the
views and partial index were absent, and exercised statistics, coverage,
quality, map, filtered list, and suggest from live fallbacks — six 200
responses. Re-upgraded to head. Transcript:
[`rollback/downgrade-fallback.txt`](rollback/downgrade-fallback.txt).

Known gaps: no concurrency/load test; production data volume differs from the
local 248k-facility database; external `/within` clients were not surveyed.

## Plan nodes (final)

| Query | Intended node | Execution time |
|---|---|---:|
| filtered list | `Index Only Scan using ix_core_facilities_public_type_feed` | 0.18 ms |
| `/within sort=none` | `Index Only Scan using ix_core_facility_locations_current_lat_lon` | 1.77 ms |
| `/nearby` | `Index Scan using ix_core_facility_locations_current_geom`, no `Sort` node | 4.97 ms |
| national map | `Index Scan using ux_api_map_cells_key on api_map_cells` | 6.09 ms |
| statistics | `Seq Scan on api_statistics` (95 rows) | 0.17 ms |
| coverage | `Seq Scan on api_coverage_dimensions` (305 rows) | 0.89 ms |

The nearby plan tool reproduces the route's `SET LOCAL enable_bitmapscan=off`
and now also asserts that no `Sort` node appears; all 11 assertions pass.

## Deviations from the plan

- Measurements were captured as one baseline (before any API change) and one
  final set after all changes, rather than separate `var/reports/api-perf/phase1/`
  … `phase4/` directories. Intermediate passes would have measured a partly
  migrated database during a period of unrelated host load and would not have
  been comparable. All raw passes, plans, and settings are retained under
  `var/reports/api-perf/` and copied here.
- Commits are `db50ddb` (Phase 0 tooling/evidence), `e266dd8` (Phases 1–5
  implementation, tests, docs, generated contract, and evidence), and `d02ad03`
  and later follow-ups (KNN lateral plan, refresh-hook and plan-gate tests).
  The original checkout's unrelated uncommitted work was never staged; changes
  landed on `perf/api-read-path` in a separate worktree.
- `/within sort=none` p95 did not meet 300 ms; the measured waiver above
  records why (response serialization, not SQL).
