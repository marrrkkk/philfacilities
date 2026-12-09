# Search improvement verification — 2026-11-24

Implements [ADR 0011](../../../decisions/0011-smart-search.md). Synthetic fixture probes and
the synthetic demo database are used for correctness; the local working snapshot
(PostgreSQL 17.5, 229,274 public facilities, 727,333 source records) is used for
the smoke benchmark and the query plans. No official record was fabricated: the
real-snapshot probes in the golden fixture are query strings only, with no
expected slugs.

| Artifact | Contents |
|---|---|
| `baseline-explain.txt` | Pre-change `ILIKE` plan on the synthetic database (sequential scans). |
| `post-change-verification.txt` | Post-change GIN plan, latency sample, suggest check on synthetic demo. |
| `real-data-explain.txt` | Real-snapshot FTS and relevance plans plus `unaccent` fallback parity. |
| `api-benchmark-real.json` | `scripts/api_benchmark.py --json` against the real snapshot (5 samples). |

## Commands and results

```text
uv run pytest --require-integration -q
600 passed

uv run ruff check . && uv run ruff format --check . && uv run mypy
All checks passed! / formatted / Success: no issues found

pnpm lint && pnpm typecheck && pnpm build
eslint clean / tsc clean / Next.js 16.4.6 production build succeeds

uv run python scripts/check_markdown_links.py
checked 458 local links; all local markdown links resolve

CI=1 pnpm exec playwright test --grep 'typeahead|typo search|did-you-mean banner|removable chip' --project=desktop-chromium
5 passed (production web build, synthetic demo env vars); includes arrow-key/Enter/Escape typeahead navigation and focus return

DATABASE_URL=.../philfacilities uv run alembic -c apps/api/alembic.ini upgrade head
0027_correction_suggestions -> 0028_smart_search applied to the working snapshot

uv run python scripts/api_benchmark.py --samples 5 --warmup 1 --timeout 60 --json
see api-benchmark-real.json
```

Real-snapshot smoke benchmark (p95, 5 samples, serial loopback — **not** a load test):

| Endpoint | p95 ms |
|---|---|
| `GET /v1/facilities?q=Silliman University&sort=relevance` | 1271 |
| `GET /v1/facilities?q=Silliman Univesity&sort=relevance` (typo) | 466 |
| `GET /v1/search/suggest?q=Silliman` | 811 |
| `GET /v1/facilities?limit=20` (unchanged browse path) | 204 |

Two real-data performance defects were found and fixed during this pass: the
exact-name branch compared a normalized SQL expression to a literal (forcing a
273k-row sequential scan), and the scored locality branch joined
`administrative_units` inside the UNION (forcing a scan of all current locations
when no place matched). Both are now indexed; the resulting plans are in
`real-data-explain.txt`.

## Tuning decisions

Scores are merged with `MAX(score)` across indexed branches; `ts_rank_cd` uses
normalization flag 2 (length normalization). Final values after the real-data
pass:

| Signal | Score |
|---|---|
| exact adjacent-lexeme name (`tsvector` phrase) | 1.0 |
| quoted/whole-query phrase substring | 0.85 |
| facility name FTS | 0.5 + 0.3 × rank |
| facility name trigram (`pg_trgm`) | 0.25 + 0.3 × similarity, threshold 0.55 |
| source key FTS | 0.42 + 0.2 × rank |
| address FTS / trigram | 0.35 + 0.2 × rank / 0.2 + 0.2 × similarity (0.55) |
| locality prefix from a resolved place | 0.35 |
| intent-only query (filters supply the narrowing) | 0.5 |

Two deliberate deviations from the original sketch: the per-item `score` became a
page-level `scores[]` array so detail and compact card shapes stay unchanged, and
the exact-name branch uses an indexed full-text phrase instead of comparing a
normalized SQL expression to a literal (the latter caused a 273k-row sequential
scan). Source identifiers are matched, never fuzzy-merged: similar IDs remain
distinct records.

## `unaccent` fallback verification

The working snapshot originally had **no** `unaccent` extension. Migration 0028
no longer requires it: generated vectors call SQL `translate()` with the shared
one-character Latin map from `text_normalization.py`, and the query side applies
Unicode NFKD. `unaccent` is attempted in a savepoint and added to the text-search
config when available. Parity was verified on the real host:

```text
with unaccent config: 'penafrancia':1
simple + translate   : 'penafrancia':1
identical: True
```

## What changed

- Migration `0028_smart_search`: generated `tsvector` columns and GIN indexes on
  facilities, source records, locations, administrative units; dedicated
  `simple` config with portable accent folding; public-only `stats.search_terms`.
- `services/search_query.py`: safe tokenization, prefix/phrase `tsquery`, category
  and place intent, source-ID detection.
- `services/search.py`: indexed hybrid ranking (exact phrase, FTS, trigram,
  locality), with the legacy `facility_search_condition` preserved.
- API: `sort=relevance` with version-2 cursors, `scores[]`, `did_you_mean`,
  `applied_intent`, `suggested_intent`, `ignore_intent`, `GET /v1/search/suggest`.
- Directory: ranked results, accessible typeahead, did-you-mean banner, removable
  intent chips, matched-term highlighting.
- Ingestion refreshes the vocabulary after publication alongside field coverage;
  a failed refresh never fails a publication. Migration
  `0029_search_terms_rights_gate` restricts vocabulary source keys to
  rights-cleared, publication-approved (or synthetic) dataset/release pairs;
  applied to the working snapshot (373,904 tokens) and covered by a view-definition
  test.

## Limits

The smoke benchmark is not a capacity test; p95 of ~1.3 s for a two-word proper
name on 229k records is acceptable for the local snapshot but should be revisited
before launch under production concurrency. The `unaccent` fallback was verified
for lexeme parity on PostgreSQL 17; the managed hosting provider's extension list
remains untested because no credentials were available, but the migration no
longer depends on it.
