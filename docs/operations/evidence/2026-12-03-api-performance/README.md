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
