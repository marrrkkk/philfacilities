# PSGC polygon validation against PSA/COD-AB barangay boundaries — short design

## Problem

HOT GeoParquet rows carry `adm4_pcode` from HOT's admin join, and
`_psgc_from_osm` (bettergov.py) trusts it as the barangay PSGC code. That join
is wrong at scale in places: in Mulanay it disagrees with the PSA/COD-AB
barangay polygons for 57 of 153 education rows (e.g. Mulanay Central
Elementary School at 13.524414, 122.406202 is stamped Buenavista
`0405628013`; the point lies in Barangay 2 `0405628008`, ~0.7 km outside the
Buenavista polygon). The existing OSM-boundary spatial fill cannot correct
this: it never downgrades a more-specific source code, and OSM has no
barangay polygons there.

## Approach chosen (user-approved 2026-12-16)

Validate existing barangay-level PSGC claims against PSA/COD-AB barangay
polygons — the same polygons already shipping with the atlas
(`apps/website/public/atlas/geo/m/*.json`, PSA/NAMRIA via OCHA COD-AB):

- New finalize pass `psgc_polygon_validation` in
  `apps/ingestion/philfacilities_ingest/domain/psgc_spatial_fill.py`,
  reusing `BoundaryIndex`/`classify(prefer_map=True)` semantics:
  - point inside a different barangay polygon → override to the containing
    barangay (derived assertion, transformation `psgc-polygon-v1`);
  - point outside every barangay polygon of its municipality → downgrade to
    the municipality code;
  - point inside its claimed barangay → unchanged;
  - overlapping polygons (conflict) or missing municipality file → unchanged.
- Scope: only current locations with a barangay-level code and coordinates,
  grouped by municipality so only needed polygon files load.
- Wiring: `finalize_data(..., polygons_path=None)` (skipped when unset, like
  curated inputs for library callers); CLI `--polygons-path` defaults to the
  repo atlas directory. Runs after `psgc_spatial_fill`.
- Polygon files: atlas feature `id` is the 9-digit code; PSGC code is the
  left-padded 10-digit form (same rule as `lib/atlas.ts`).

## Effects and limits

- Fixes live data on the next finalize/publish run; no re-ingest needed.
- HOT adm4 claims stay as the initial assertion; overrides keep an assertion
  trail (derived), per existing spatial-fill practice.
- Atlas polygons are COD-AB-derived, not surveyed PSA boundaries; containment
  is evidence, not legal truth — same standard as the existing spatial fill.

## Rejected

- Dropping HOT adm4 entirely: loses mostly-correct barangay coverage.
- Curated corrections per facility: doesn't scale to a systematic join error.
- Adapter-time validation: misses PBF/spatial-fill assignments and existing
  rows; finalize pass covers all sources uniformly.
