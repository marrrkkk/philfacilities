# 0015 — Read-side projections, additive geospatial options, and single-pass serialization

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

The national map re-clustered every current location per request; statistics,
coverage, and quality rescanned large tables; `/nearby` sorted by exact
distance; and `conditional_json` encoded every cached body twice. Fetching a
facility detail repeated loader queries already issued for its summary.

## Decision

- Add derived, read-only projections: `stats.api_map_cells` (multi-resolution
  cell sums), `stats.api_statistics`, `stats.api_coverage_dimensions`, and
  `stats.api_coverage_regions`, each with a unique index and a live-query
  fallback. A partial `(facility_type, updated_at, id)` index serves filtered
  lists. Refresh after publication; advance `stats.api_read_state` only when
  every view succeeds.
- `as_of` on aggregate endpoints is the projection refresh time, which makes
  their ETags stable and `If-None-Match` return `304`. Missing read state falls
  back to request time.
- `/within` gains `sort=updated|none|distance`, defaulting to today's ordering;
  `none` uses numeric bounds and `distance` uses KNN. `/nearby` uses the
  `<->` KNN operator with `SET LOCAL enable_bitmapscan=off`. No `/v1` field is
  added, removed, or reordered by default.
- `conditional_json` encodes once with `ensure_ascii=False`, hashes the exact
  bytes sent, and returns `Response` (304 framing unchanged). Facility detail
  shares a request-scoped loader bundle with `build_summaries`, so no loader
  statement repeats.

## Consequences

- Projections can be stale between publication and refresh; the fallback and
  the read-state timestamp bound that window. Cell centroids are approximate
  to half a stored cell; filtered maps use the live query.
- All changes are reversible: downgrade drops indexes/views, and the API keeps
  working from live queries. Canonical data is never rewritten.
