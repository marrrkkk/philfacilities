# 0011 — Native full-text and trigram search with deterministic intent

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

Directory search used `ILIKE '%q%'` over names, source keys, addresses, and
locality names. Substring matching cannot tolerate a typo, has no relevance
ranking, and knows nothing about common Filipino abbreviations or "category +
place" queries. The registry holds roughly 97k facilities and 258k source
records, and is served from PostgreSQL/PostGIS with a read-only FastAPI `/v1`
contract. A second search service would need its own publication-gate sync and
an extra deployment on a single-dyno host.

## Decision

- Keep search inside PostgreSQL. Migration `0028_smart_search` adds generated
  `tsvector` columns with a dedicated `simple` configuration, GIN indexes, and a
  public-only `stats.search_terms` materialized view. Accent folding uses a
  shared SQL `translate()` map so no host dependency on `unaccent` exists; the
  extension is added as an extra dictionary only when it can be installed.
  Existing trigram indexes provide the typo fallback.
- Rank with weighted full-text scores merged with trigram scores; exact names
  rank first. Queries are parsed in pure Python (`services/search_query.py`),
  which sanitizes tokens before building any `tsquery` and maps search words and
  abbreviations onto canonical taxonomy values.
- `GET /v1/facilities?sort=relevance` opts into ranked results, a version-2
  cursor, and `did_you_mean` / `applied_intent` / `suggested_intent` metadata.
  The default browse path keeps its ordering and v1 cursors. A separate
  `GET /v1/search/suggest` powers typeahead.
- Intent that is high confidence becomes a real filter and a removable chip;
  ambiguous intent is suggestion-only. Explicit caller filters win. A removed
  chip is recorded as `ignore_intent` in the shareable URL.
- No LLM or embedding model runs at query time. Semantic/vector search and an
  external search engine remain out of scope until a concrete need appears.

## Consequences

- Search results can change with synonym or threshold tuning; the golden probe
  set and integration tests are the guardrail, and source values are untouched.
- Relevance ordering needs a different cursor shape, so cursors are versioned
  and the two orderings cannot share one.
- The vocabulary view is refreshed after publication like field coverage. A
  failed refresh never fails a publication; suggestions may be briefly stale.
  Migration `0029_search_terms_rights_gate` applies the same rights/publication
  gate to source-key tokens as the API, using the shared definition in
  `services/search_terms_sql.py`.
- Source identifiers are matched, never fuzzy-merged: similar IDs stay distinct
  records, preserving canonical identity rules.
- The `simple` config has no Tagalog stemmer; Filipino coverage comes from
  normalization and a small, reviewable alias map rather than invented
  morphology. On the 229k-record working snapshot a relevance query is roughly
  0.5–1.3 s (smoke benchmark, not a load test); the indexed access path is
  recorded in `docs/operations/evidence/2026-11-24-search-improvement/`.

## Evidence

`apps/api/philfacilities_api/services/search.py`,
`apps/api/philfacilities_api/services/search_query.py`,
`apps/api/migrations/versions/0028_smart_search.py`,
`apps/api/migrations/versions/0029_search_terms_rights_gate.py`,
`tests/test_search_query.py`, `tests/test_smart_search.py`,
`tests/fixtures/search_golden_queries.json`, and `docs/api.md` §6.
