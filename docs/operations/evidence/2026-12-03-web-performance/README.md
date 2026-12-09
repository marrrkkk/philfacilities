# Web performance pass — 2026-12-03

Scope: directory search and first render, route navigation, satellite tile
paint, redundant API requests, and browser caching. The component audit that
preceded this pass is in
[`../2026-12-03-web-component-audit/README.md`](../2026-12-03-web-component-audit/README.md).

## What changed

- **Directory coverage no longer blocks the page.** The shell, search form,
  filters, and results render from the facility page request. `/v1/statistics`
  streams into a Suspense strip (`components/directory/directory-coverage.tsx`,
  `components/directory/directory-stats-strip.tsx`) and fills the geocoded count
  and as-of date when the aggregate is ready. The strip has no client hooks, so
  it does not add work to the directory client bundle.
- **Search typeahead is debounced and cached.** Suggestions wait 140ms after the
  last keystroke, reuse up to 40 recent query results, and are cancelled on
  submit, filter, reset, and unmount (`components/directory/directory-search.tsx`).
- **Reference data is cached in the browser only.** `/v1/taxonomy` is kept for
  24 hours and `/v1/statistics` for 60 seconds, keyed by request URL
  (`lib/api/api.ts`). Facility list, map, detail, assertion, and history calls
  remain uncached and `cache: "no-store"` on the server.
- **Atlas category counts are supporting detail.** Cached per filter key for 60
  seconds; uncached keys wait 260ms so map tiles and markers start first
  (`components/atlas/facility-atlas.tsx`).
- **Satellite mode paints low resolution first.** A zoom-4 country tile loads
  before every other request and is stretched under missing tiles, with the
  previous base kept during zoom. Preview and base tiles outrank full-resolution
  work; queued tiles that leave the viewport are pruned; `/map` responses
  preconnect and preload the base tile (`components/atlas/use-satellite-tiles.ts`,
  `lib/map-style.ts`, `proxy.ts`). The tile cache is 384 entries.
- **Boundary culling is memoised.** Feature bounds are computed once per boundary
  object instead of on every canvas frame (`components/atlas/satellite-geometry.ts`).
- **The school profile no longer makes a duplicate API call.** `FacilityDetail`
  already embeds `SchoolProfileOut`, so `/v1/schools/{id}` is only used by API
  clients that need the legacy wrapper. Health licences still require their
  endpoint (`app/facilities/[id]/page.tsx`, `lib/facility-view.ts`).
- **Typeahead uses a name-only path.** `/v1/search/suggest` tries the indexed
  `lower(display_name) LIKE 'prefix%'` lookup first (migration
  `0042_facility_name_prefix`), then full-text and trigram name matches only if
  the prefix cannot fill the small facility slot. Address, source, and locality
  branches are skipped, duplicate labels collapse, and place suggestions must
  match every typed word (`api/search.py`).
- **A category-only query skips the text-score union.** `q=school` or
  `q=hospital` is fully expressed by its taxonomy filter, so the list endpoint
  uses the indexed filter path instead of scanning every facility to produce a
  constant score (`api/facilities.py`).
- **Place intent no longer empties common searches.** `City of Manila` now
  outranks the same-named barangay, near-identical city names are separated by
  the query's distinguishing tokens, and barangay-level matches are suggestions
  rather than applied filters. `q=manila` returns 349 facilities instead of 0,
  `q=hospital` returns 73,641 instead of 0, and `q=dela cruz` returns 81 instead
  of 0 (`services/search_query.py`, `services/search_terms.py`).
- **`quezon city` now selects Quezon City.** The place score used only the
  wrapper-stripped name (`quezon`), so the many municipalities called Quezon
  and the province of Quezon crowded Quezon City out of the candidate list.
  Scoring now keeps the full name when the query contains it, and the intent
  tie-break compares query-token coverage. `q=quezon city` returns 622
  facilities in 0.12s instead of falling back to a 0.4–0.6s text scan
  (`services/search_terms.py`, `services/search_query.py`).
- **A municipality filter is one indexed prefix, not a province-wide scan.**
  The old five-digit group check matched any municipality whose code started
  with the same five digits, which is every municipality in a province:
  `municipality_code=0702201000` (Alcantara) returned 2,151 facilities instead
  of 8. The filter now uses the five-digit city code only when it is a complete
  region-level city (`<prefix>00000`), and migration
  `0043_location_current_psgc` adds a partial
  `(psgc_code text_pattern_ops, facility_id) WHERE is_current IS TRUE` index so
  the prefix probe is an index-only scan. Manila keeps its 349 facilities and
  `q=manila` falls from 0.38–0.48s to 0.10–0.12s; the Alcantara filter falls
  from ~0.3s to 0.07–0.08s (`api/query.py`,
  `migrations/versions/0043_location_current_psgc.py`).
- **Map and aggregate queries use the read path they were indexed for.** The
  map endpoint keeps numeric `Decimal` viewport bounds so PostgreSQL can use
  the current-location btree, skips the 501-row probe for wide viewports, and
  tunes transaction-local parallel settings for national aggregates. Statistics
  and quality summaries share the same helper, and the quality summary combines
  its facility counts into one scan (`api/facilities.py`, `db.py`,
  `api/statistics_routes.py`, `api/quality_routes.py`).

## Baseline

Measured on the local web dev server, warm, against the local API and database.
These figures include dev-mode compilation overhead on the first request of a
route.

| Route | TTFB | Total | Bytes |
|---|---:|---:|---:|
| `/facilities/directory` | 0.82s | 2.30s | 184,920 |
| `/facilities/map` | 0.40s | — | — |
| `/facilities/map?view=satellite` | 0.34s | — | — |
| `/facilities/sources` | 1.7–5.1s | — | 900,782 |
| `/facilities/methodology` | 1.5–4.6s | — | 294,888 |

Warm API baseline:

| Request | Time | Bytes |
|---|---:|---:|
| `/v1/facilities?limit=20` | 0.17s | 21,947 |
| `/v1/statistics` | ~1.0s | 3,144 |
| `/v1/taxonomy` | 0.02s | 10,083 |
| `/v1/sources` | 0.05s | 145,253 |
| `/v1/facilities/map` (national) | 1.99s | 7,201 |
| `/v1/monitoring` | 0.37s | 55,868 |

## After

Production build (`pnpm --filter @philfacilities/website build`), served with
`next start --port 3002`, local API and database, each route warmed and measured
over repeated runs:

| Route | TTFB | Total | Bytes |
|---|---:|---:|---:|
| `/facilities/directory` | 0.025–0.042s | 0.155–0.191s | 154,967 |
| `/facilities/directory?q=manila&sort=relevance` | 0.027–0.042s | 0.160–0.177s | 204,221 |
| `/facilities/map` | 0.022–0.031s | 0.025–0.034s | 44,954 |
| `/facilities/map?view=satellite` | 0.021–0.029s | 0.024–0.033s | 45,379 |
| `/facilities/sources` | 0.019–0.027s | 0.174–0.209s | 784,334 |
| `/facilities/methodology` | 0.045–0.058s | 0.056–0.068s | 253,938 |
| `/facilities/facilities/los-ba-os-senior-high-school` | 0.021–0.030s | 0.152–0.192s | 121,495 |

The directory sends 29,953 fewer HTML bytes (−16%) and starts streaming at
0.02–0.04s instead of waiting for the statistics scan. The source register is
116,448 bytes smaller (−13%) and the methodology page 40,950 bytes smaller
(−14%) from the component split that preceded this pass. The school profile
completes in 0.15–0.19s with one fewer API request.

Transfer sizes with `curl --compressed` (gzip; the `Bytes` column above is the
uncompressed HTML document):

| Route | Total | Transfer |
|---|---:|---:|
| `/facilities/sources` | 0.18–0.21s | 69.7 KB |
| `/facilities/data` | 0.075–0.11s | 36.1 KB |
| `/facilities/status` | 0.12–0.20s | 29.6 KB |
| `/facilities/directory` | 0.155–0.196s | 30.3 KB |
| `/facilities/map` | 0.023–0.034s | 10.2 KB |
| `/facilities/methodology` | 0.056–0.076s | 42.5 KB |

Warm API after the query changes:

| Request | Time | Bytes |
|---|---:|---:|
| `/v1/sources` | 0.035s | 145 KB |
| `/v1/monitoring` | 0.04s | 55.8 KB |
| `/v1/quality/summary` | 0.30s | 13.5 KB |
| `/v1/statistics` | 0.033–0.036s | 3.1 KB |
| `/healthz` | 0.006s | — |
| `/v1/facilities/map` national | 0.08s | 7.2 KB |
| `/v1/facilities/map` Manila viewport | 0.22s | — |
| `/v1/facilities/map` sparse wide viewport | 0.13s | — |

The national map was 1.2–2.4s before the numeric-bounds and parallel-aggregate
changes; `/v1/statistics` was ~0.87s and `/v1/quality/summary` ~0.44s. The
merged read-path projections (migrations `0038`–`0041`) moved the national map
and statistics onto the pre-aggregated path; the values above are from the
combined tree after that merge.

The baseline was dev mode and the after run is a production build, so part of
the TTFB drop is build mode. The streaming behaviour is visible within the
production build itself: the coverage strip is present in the completed
document while the shell arrives at 0.02–0.04s.

## Commands

```bash
pnpm --filter @philfacilities/website typecheck
pnpm --filter @philfacilities/website lint
pnpm --filter @philfacilities/website build

# With the API on :8010 and the build on :3002
for path in /facilities/directory /facilities/map /facilities/sources \
  /facilities/methodology /facilities/facilities/los-ba-os-senior-high-school; do
  curl -s -o /dev/null -w "$path ttfb=%{time_starttransfer}s total=%{time_total}s bytes=%{size_download}\n" \
    "http://127.0.0.1:3002$path"
done
```

Static checks: TypeScript clean, ESLint clean, production build compiled all 16
routes (`/`, `/_not-found`, `/about`, `/api`, `/data`, `/data/[dataset]`,
`/data/dictionary`, `/directory`, `/explore`, `/facilities/[id]`,
`/intake-preview`, `/map`, `/mcp`, `/methodology`, `/sources`, `/status`).

The final tree also passed the complete API suite:
`uv run pytest --require-integration -q` → **722 passed in 147.19s**, with
`ruff check`, `ruff format --check`, and `mypy` clean. The targeted atlas
Playwright run (`opens in 3D and switches`, `divides satellite count clusters`,
`keeps the 3D map visible while drilling`) passed 3/3 against the production
build.

## Search measurement

Warm API timings on the full local database (`curl -w '%{time_starttransfer}'`,
24 results per page, 3 runs after the first):

| Query | Before | After |
|---|---:|---:|
| Typeahead `manila` | 0.55–0.82s | 0.027–0.046s |
| Typeahead `school` / `hospital` | — | 0.022–0.040s |
| Typeahead `quezon city` / `dela cruz` | — | 0.038–0.053s |
| Relevance `school` | 1.1–1.5s | 0.11–0.12s |
| Relevance `hospital` | — | 0.09–0.10s |
| Relevance `manila` | 0.29s but 0 items | 0.10–0.12s, 349 items |
| Relevance `quezon city` | 1.1–1.5s | 0.115–0.12s, 622 items |
| Relevance `dela cruz` | 1.1–1.5s | 0.19–0.27s, 81 items |
| Filter `municipality_code=0702201000` | ~0.3s, 2,151 items | 0.07–0.08s, 8 items |

The first request for a new query shape is slower (0.8–1.9s) because the
database compiles the search plan; subsequent requests reuse it. The old
`manila` result was fast only because a false barangay intent made the query
return nothing.

## Satellite measurement

A temporary Playwright probe loaded `/facilities/map?view=satellite` against the
real Esri tile service (no route mocks), sampled the canvas before and after a
wheel zoom, and recorded every tile request. The probe was removed after the
run.

| Observation | Result |
|---|---:|
| Zoom-4 base tile in the `Link` preload header | yes |
| First tile request (zoom-4 base) | 0.22s |
| Responsive satellite canvas | 1440×831 |
| Time to first imagery response (warm) | 0.89s |
| Tile responses within 1s / 3s | 2 / 59 |
| Total tile responses (load + zoom in/out) | 157, 0 failures |
| Near-black pixels, initial | 0.23% |
| Near-black pixels, zoom-in early | 0.40% |
| Near-black pixels, zoom-out early | 0.21% |
| Distinct colours, initial | 28,377 |

The zoom-in sample was taken 0.9s after the wheel event, before the sharper
tiles finished, and still had 28,942 distinct colours. Near-black is measured
as luminance below 12/255 over a 40% central sample of the canvas. No blank or
black frame was observed; the base tile provides imagery under every gap and
the previous base stays on screen during a zoom step. A cold run (first route
visit, dev-mode compile) returned the first imagery in 6.9s; the warm
production run is the meaningful figure.

Existing regression tests:

```bash
PLAYWRIGHT_BASE_URL=http://127.0.0.1:3002 \
  pnpm exec playwright test e2e/atlas.spec.ts --project=desktop-chromium \
  --grep "opens in 3D and switches|divides satellite count clusters|keeps the 3D map visible while drilling"
```

Result: 3 passed. The 3D/satellite switch test was re-run alone after the final
directory refactor and passed again.

Directory and profile tests against the same build:

```bash
PLAYWRIGHT_BASE_URL=http://127.0.0.1:3002 \
  pnpm exec playwright test e2e/app.spec.ts --project=desktop-chromium \
  --grep "landing state shows measured coverage"

# The default profile fixture is not in the local database, so point the test
# at a real local school that carries OSM evidence.
PLAYWRIGHT_BASE_URL=http://127.0.0.1:3002 \
  PHILFACILITIES_E2E_SCHOOL_NAME="Los Baños Senior High School" \
  PHILFACILITIES_E2E_SCHOOL_SLUG="los-ba-os-senior-high-school" \
  PHILFACILITIES_E2E_SOURCE_ATTRIBUTION="© OpenStreetMap contributors, via Geofabrik" \
  PHILFACILITIES_E2E_SOURCE_RECORD_KEY="way/1360332168" \
  pnpm exec playwright test e2e/app.spec.ts --project=desktop-chromium \
  --grep "shows provenance, source attribution"
```

Results: landing coverage and profile provenance passed. The typeahead tests
were skipped because they require the synthetic demo dataset, and the default
search/profile fixtures are not in the full local database. Those are fixture
gaps, not render failures; the same pages were also checked directly with
`curl` and the local API.

## Limitations

- Measurements are one host, warm cache, no network throttling and no Lighthouse
  run. The 2.1s tile figure depends on the public Esri service.
- The baseline was captured in dev mode before the changes; a clean
  production-vs-production comparison of the old tree was not available.
- The environment restarts long-running commands. Full-suite E2E was not
  reliable here; targeted browser tests and static builds are the evidence.
- `/facilities/sources` still renders every monitored dataset. It is 69.7KB
  over the wire (784KB uncompressed HTML); pagination or progressive disclosure
  would be a separate content decision, not a rendering fix.
