# 0014 — Read-API search performance: scoped trigram threshold, one-pass count, name-first suggest

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

The read API's relevance search evaluated the same scored six-branch `UNION ALL`
twice (count and page), ran the full plan for a few typeahead names, and let the
trigram GIN index return 5,088 candidates at the default 0.3 threshold only to
discard all but one with the query's own 0.55 filter. Absolute timings were
collected under heavy unrelated host load, so plans and repeated relative
comparisons were used as the decision evidence.

## Decision

- `PHILFACILITIES_SEARCH_TRIGRAM_THRESHOLD` defaults to `0.55`. It is applied
  with `set_config(..., true)` around facility-search statements only and
  restored before place lookup and `did_you_mean`. A global connection setting
  was rejected: a fixture comparison showed 0.55 loses province, region, and
  barangay candidates that 0.3 returns for `Synthetic City A1-1`.
- The first relevance page with `total=true` and no cursor derives `total` from
  `count(*) OVER ()` on the page query, so the scored set is evaluated once.
  Cursor pages keep the separate count because a post-cursor window count would
  report remaining rows, and carrying a total in the cursor would change the
  contract. Browse and `total=false` are unchanged.
- `/v1/search/suggest` is name-first: escaped `ILIKE` on `display_name`, then a
  trigram fallback, with the full scored plan as a last resort. Place
  suggestions and `did_you_mean` always run. This deliberately drops
  source-record and address matches from typeahead; they remain on the results
  page. No `/v1` field or default changed.

## Consequences

- Search and suggest latency should improve substantially; recall on the
  suggestion surface narrows to facility names and places.
- The threshold is a tuning knob, not a second source of truth; it does not
  change ranking scores or the publication gate.
- Every path has a fallback: the full plan for suggest, and the separate count
  for cursors and browse. Reverting is code-only.
