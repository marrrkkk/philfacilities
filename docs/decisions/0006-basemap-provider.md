# 0006: MapLibre renderer with a configurable, licensed basemap

- **Status:** Proposed for production; OpenStreetMap demo configuration in use
- **Date:** 2026-11-15

## Context

The map must remain a client of the public API, work without a vendor lock-in, and
show correct attribution. OpenStreetMap's public raster tile service is acceptable
for low-volume evaluation but is not a production SLA, and a licensed provider has
not been selected. Tile providers differ in URL templates, attribution text, and
maximum zoom.

## Decision

- Use MapLibre GL JS for facility-profile location maps, independent of any tile
  provider.
- The `/map` atlas uses Three.js for its 3D/2D presentations and a custom canvas
  raster renderer for satellite mode, so the atlas does not depend on MapLibre.
- Build the profile raster basemap from `NEXT_PUBLIC_MAP_TILE_URL`,
  `NEXT_PUBLIC_MAP_TILE_ATTRIBUTION`, and optional
  `NEXT_PUBLIC_MAP_TILE_MAXZOOM`.
- Build satellite imagery from `NEXT_PUBLIC_SATELLITE_TILE_URL` and
  `NEXT_PUBLIC_SATELLITE_TILE_ATTRIBUTION`.
- Default to OpenStreetMap raster tiles for profile maps and Esri World Imagery
  for satellite mode **for the current local/demo deployment only**, with
  visible attribution; neither is a production tile-provider commitment.
- Keep attribution visible and accurate. If a custom tile URL is configured
  without attribution, render no attribution rather than borrowing
  OpenStreetMap's credit; deployments must treat that as a configuration error.
- Do not hardcode provider API keys in the web client. If a provider requires a
  secret, use its documented public-token or proxy mechanism and review the terms.
- Keep the accessible area/facility lists and the tile-failure notice available
  when imagery fails.
- Select and record a production provider, licence, attribution, and usage limits
  before public launch.

## Consequences

- Switching providers does not require a code change, only a reviewed build-time
  configuration change.
- The demo's OSM dependency is explicit and must not be presented as a production
  commitment.
- The production provider and licence decision remains open.

## Evidence

`apps/website/src/lib/map-style.ts`,
`apps/website/src/components/atlas/satellite-map.tsx`,
`apps/website/src/components/map/location-map.tsx`, `.env.example`, and the map tests
in `apps/website/e2e/app.spec.ts` and `apps/website/e2e/atlas.spec.ts`.
