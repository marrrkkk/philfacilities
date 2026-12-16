# Web app

> **Implementation**: `apps/website/`
> **Stack**: Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui primitives, MapLibre GL JS (facility profiles)
> **Data source**: the public API only, through `packages/api-client`
> **See also**: [Public API](api.md) · [Design system](design-system.md) · [Data dictionary](data-dictionary.md)

The web app is a client of the canonical API. It never connects to PostgreSQL and never imports ingest internals.

## 1. Routes

The app is deployed with `basePath: "/facilities"` so it can live at
`philapi.tech/facilities` alongside sibling dataset clients. Every route below
is served under that prefix (for example `/directory` →
`/facilities/directory`). `next/link` applies the prefix automatically; plain
anchors and `next/image` sources must include it explicitly. The root `/`
redirects to `/facilities` at the edge.

| Route | Purpose |
|---|---|
| `/` | Landing page with search, measured coverage, entry points, and provenance explanation |
| `/directory` | Searchable, filterable facility list with cursor pagination and a map link |
| `/map` | Two-mode facility map: accessible 2D plan (default) and satellite imagery, with atlas drill-down, filters, and facility markers |
| `/saved` | Client-side saved-facility list: identifier references only (`localStorage`), each re-fetched from the API on load; merged/unpublished entries are flagged, never rendered from stored payloads |
| `/compare?ids=` | Side-by-side comparison of up to 3 facilities by id, re-fetched server-side; unknown ids render an explicit not-found column and missing values read "Not recorded" |
| `/emergency`, `/emergency/[slug]` | First-aid topics (animal bite/rabies, snakebite, chest pain & stroke) sourced from WHO guidance with per-step source links, hotline `tel:` links, and CTAs to capability/subtype-filtered directory results. Pages state plainly what the registry does not record (e.g. antivenom stock) and carry a specialist-review-pending line until a named reviewer signs off (evidence: `docs/operations/evidence/2026-12-16-emergency-content/`) |
| `/explore` | Redirects to `/map`, preserving the drill state and mode |
| `/facilities/[id]` | Canonical profile: classification, location, typed details, source evidence, assertions, history, warnings |
| `/data` | Dataset catalogue with release, rights, publication, and quality state |
| `/data/[dataset]` | Dataset metadata and release history |
| `/data/dictionary` | Field definitions, null semantics, precision, provenance, match statuses |
| `/methodology` | Public, illustrated explanation of the nine-stage pipeline, validation, identity, rights, geography, delivery, replay, and how to audit a record |
| `/sources` | Agency/source register and freshness state |
| `/api` | API reference: base URL, quick start, searchable endpoint catalogue, and contract rules |
| `/api/docs` | Interactive API docs in the website design system: searchable endpoint explorer loaded from `/openapi.json`, with parameters, curl examples and live send-request responses via the same-origin proxy. The API serves no docs UI of its own. On screens below `lg` the content leads full-width and the endpoint explorer (search, family filter, section and endpoint list) sits behind a persistent "Browse endpoints" bar showing the current selection; picking an entry closes the panel, scrolls the content to the top, and reveals the new page. At `lg` and above it is the always-visible sidebar |
| `/mcp` | MCP guide: read-only AI access, client setup, curated tools, reading rules, and configuration |
| `/about` | Mission, governance, contribution, and correction routes |
| `/status` | Service and ingestion status measured from the API |
| `/error`, `/not-found` | Shared error and 404 states. There are deliberately no route `loading.tsx` skeletons: navigation keeps the current page until the next is ready, GOV.UK-style |

Route files live in `apps/website/src/app/`; reusable components in `apps/website/src/components/`.

## 2. Rendering and data flow

- Server components fetch from the API in `apps/website/src/lib/api/api.ts` using `API_BASE_URL`.
- Browser components call the API through the Next.js same-origin proxy at `/facilities/api`, which `next.config.ts` rewrites to `API_BASE_URL`. A LAN client therefore needs only the web port: the API stays on its loopback origin and needs no CORS entry for every LAN address. Set `NEXT_PUBLIC_API_URL` only when the browser should call a separate public API origin; it is inlined at build time and allowed by the CSP.
- Live facility data uses `cache: "no-store"`. Reference data (administrative units, source register) may use short `revalidate` windows (30–300 seconds). Never cache facility data indefinitely.
- The browser cache is for reference data only: `/v1/taxonomy` is kept in memory for 24 hours and `/v1/statistics` for 60 seconds, keyed by request URL. Facility list, map, detail, assertion, and history requests are never cached in the browser. The API's own `Cache-Control` headers still apply.
- Live data pages use `export const dynamic = "force-dynamic"` so counts, status, and provenance are not frozen at build time.
- A 404 from a detail endpoint maps to `notFound()`. Other failures surface an error state; they do not render invented fallback data.
- The browser map calls `/facilities/api/v1/facilities/map`; server components use the internal API origin.
- All API types come from `@philfacilities/api-client/schema`. Do not redeclare response shapes by hand.
- Category, subtype, inclusion, ownership, operator, kind, access, and contact labels come from `GET /v1/taxonomy`, mapped in `apps/website/src/lib/taxonomy.ts`. Do not add a second hardcoded vocabulary.

```text
browser → Next.js server component → lib/api.ts → API_BASE_URL → FastAPI /v1
browser → /facilities/api/* → Next.js rewrite → API_BASE_URL → FastAPI /v1
browser → 2D/satellite map → /facilities/api/v1/facilities/map → FastAPI /v1
browser → facility-profile map → MapLibre → OpenStreetMap tiles
```

## 3. Directory

`apps/website/src/app/directory/page.tsx` reads every filter from the URL, so results are linkable and reloadable. It sends the same filter vocabulary as the API: query, type, subtype, inclusion class, ownership, ownership type, operator type, facility kind, function, PSGC levels, source, coordinate presence, precision, reference period, and update time.

- The directory has two states. The landing state follows the open-data portal pattern: headline, search, a measured coverage strip, and a "Recently updated" list of compact facility rows. Once a query or filter is submitted, the coverage strip is replaced by a "Browse facilities" heading, a "Showing … of … facilities" count, and the full result list. Coverage figures come from `/v1/statistics` and `/v1/sources`; they are never invented and disappear as soon as a search starts. The fast figures render with the page from requests it already needs; the aggregate geocoded count and as-of date stream into a Suspense boundary, so the search form, filters, and results never wait for `/v1/statistics`.
- Filters are always visible in one wash panel: search plus a primary row (category, location, sort) and a "More filters" disclosure holding every other API filter. The disclosure opens automatically when an advanced filter is present in the URL and shows the number of active advanced filters. Applying or resetting filters uses the same in-place request as search: the query is preserved, the URL is updated for reloads, and the button spinner and result skeletons show progress without navigation.
- Search runs only when the user submits the form (Search button or Enter). Typing updates the controlled input and the suggestion listbox but never replaces results, the URL, or the coverage figures; the stats disappear only after a search is submitted. An in-place search aborts stale requests and replaces only the count, cards, pagination, filter chips, and map link. The URL stays shareable via `history.replaceState`.
- Pagination and map links use the `sort` from the live API response, not the server render's stale default, so a relevance cursor is never sent with `sort=updated`. An old or hand-edited URL with a mismatched cursor is detected and retried from the first page with a visible notice instead of an error.
- A record without coordinates still appears in text search, labelled rather than hidden.
- Each result shows compact registry identifiers from `source_refs` (e.g. `CHED 04131`, `DepEd 427036`, `OSM way/156623883`) so same-named facilities stay distinguishable.
- A linked child also shows a "Part of" link to its parent. The parent and child remain separate directory results; the link never expands the parent's identifiers into the child's own registry line.
- In-place searches never navigate: the Search button shows a spinner and “Searching…”, and the previous results stay visible (marked busy) until the new ones arrive — no skeleton rows anywhere. Route navigations likewise have no skeleton screens: there are no route-level `loading.tsx` files, so the current page stays in place until the next page is ready, and header `Link` prefetch makes repeat navigations feel instant, GOV.UK-style.
- Queries use the relevance path (`sort=relevance`), so exact names and typo-tolerant matches outrank partial ones. Detected intent (category words, unambiguous region/province/municipality names) is applied by the API and shown as removable chips; `ignore_intent` in the URL records removed chips. Ambiguous matches and barangay-level place names appear as dashed suggestion chips and are never applied silently.
- A "Did you mean" banner offers a corrected query from public data only; clicking it re-runs the search. The search box also exposes an accessible typeahead listbox (`combobox`/`listbox`, arrow/Enter/Escape, `aria-live`) backed by `/v1/search/suggest`. Suggestions wait 140ms after the last keystroke, reuse up to 40 recent query results, and are cancelled on submit, filter, or reset so stale requests cannot overwrite newer state. Matched terms in result names are highlighted client-side after ranking; no `ts_headline` rescan runs across all candidates.
- Geography options load hierarchically (region → province → municipality → barangay); a bookmarked child code resolves directly. Barangays are loaded only for the selected city/municipality.
- "Near me" (`near=1&lat=&lon=&radius_m=`, default 5 km, max 50 km) switches the results area to the `/v1/facilities/nearby` endpoint with the other active filters forwarded. Cards carry a straight-line distance label tied to the recorded point's precision. Geolocation is requested only from the button; denied/unavailable locations leave the current results untouched, coordinates are never persisted, and clearing the mode preserves all other filters.
- Subtype options are grouped under taxonomy category; selecting a category must not silently keep an incompatible subtype.

When adding a filter: add it to the API query builder first with an API test; then the directory and map pages; preserve it in map/list links; add a Playwright assertion if it changes visible results.

## 4. Map

`apps/website/src/app/map/page.tsx` renders the client component
`components/atlas/facility-atlas.tsx`. The 2D drawing lives in
`components/atlas/atlas-map.tsx`; satellite imagery is rendered by
`components/atlas/satellite-map.tsx`. (The Three.js 3D scene was removed;
2D is the default presentation.)

- `/map` has two modes, selected with `components/map/map-mode-switch.tsx`:
  **2D** (default, accessible SVG plan) and **Satellite** (real imagery under
  the atlas boundaries). The URL records the mode as `view=satellite` only;
  2D is omitted from generated links because it is the default, and a legacy
  `view=3d` is ignored. `/explore` redirects to `/map` and preserves `r`, `p`,
  `m`, `b`, and `view`, so older atlas links keep working.
- Satellite mode is not MapLibre. `satellite-map.tsx` draws satellite raster
  tiles to a canvas (default: EOX Sentinel-2 cloudless — Esri's World Imagery
  CDN returns 403 for some Philippine networks, leaving the canvas blank;
  `NEXT_PUBLIC_SATELLITE_TILE_URL` still overrides), then overlays the
  current atlas boundaries,
  hover/selection states, and facility markers. Drag pans, wheel or pinch
  zooms, arrow keys pan, and `+`/`-` zoom. Clicking a boundary drills down and
  clicking a marker selects the facility. On touch, only a tap (under 10px of
  movement, single finger, no preceding pinch) clicks: a drag, a pinch, or
  lifting the last finger after a pinch never drills or zooms to a marker,
  and pinch zoom is damped when the fingers start close together. A
  tile-failure notice keeps the
  boundaries, area selector, and facility list usable. Attribution stays
  visible in the canvas and in the details panel.
- Tiles load centre-first and reuse a cached ancestor as a blurry preview, so
  the first imagery paints before full-resolution tiles arrive. A single zoom-4
  country tile is requested first and stretched under any gap, so the canvas is
  never black while panning or zooming; preview and base tiles outrank
  full-resolution work, and queued tiles that leave the viewport are dropped
  before they are fetched. `/map` responses preconnect to the imagery origin and
  preload the base tile. The renderer keeps a bounded 384-tile LRU cache and
  retries transient failures. The selected area's bounds frame the first
  request, so the initial fit does not trigger a second tile or marker request.
- The area selector, breadcrumbs, child-area list, category totals, and recent
  facilities are shared by both modes. Directory links open satellite mode
  (`view=satellite`) and carry their filters; `/map` shows those filters as
  removable chips and forwards them to the map, list, and category queries.
  Clearing the chips removes only the facility filters, not the area selection.
- Viewport queries to `/v1/facilities/map` abort stale requests. Points are
  returned up to 500; above that the server returns count clusters, so wide
  views always draw markers. The 2D request starts as soon as the national
  bounds are known instead of waiting for the atlas index; deep links still
  wait for the index because the selected area's bounds come from it. Satellite
  mode requests markers for the current
  viewport and zoom (debounced) so count circles divide as the user zooms in;
  clicking a cluster zooms two levels and re-clusters, while clicking a marker
  opens the facility card. While a viewport response is pending the panel
  shows a dash placeholder instead of a blocking overlay or spinner, and the imagery and
  boundaries stay interactive.
- Markers reflect recorded precision; do not render a `barangay_centroid` or
  `unknown` point as a building-level pin.
- The details panel and child-area list are the full text alternative: every
  mapped area and recent facility remains reachable without reading the canvas.
  The map must remain usable if satellite tiles fail.

### 2D plan

- `atlas-map.tsx` owns the accessible SVG plan view (Mercator projection,
  staggered shape fade-in, hover/focus labels, facility markers and count
  clusters). When the framing changes — drilling into an area or focusing a
  barangay — the whole plan zooms from the previous framing to the new one
  over a time-based 650 ms ease (`cubic-bezier(0.22, 0.61, 0.36, 1)`, the
  timing the removed 3D camera used), applied as a CSS transform on the
  shapes/markers group so paths are not regenerated per frame. The plan also
  pans and zooms like satellite: drag to pan (clicks after a drag are
  suppressed), wheel/pinch/double-click to zoom around the cursor, arrow
  keys to pan and `+`/`-` to zoom when the map is focused, and the Reset view
  button returns to the fitted framing. Reduced-motion users get new
  framings instantly. The decorative marker pulse runs briefly after the
  marker set changes and then settles to a static ring.
- Drill transitions have no blank state: the previous collection stays on screen
  until the next boundary file arrives, the child-area list updates immediately
  from the index, and no full-screen "Rendering…" overlay or facility spinner
  is shown. Area selection is disabled only while the swap is pending, so a
  click cannot be interpreted against the previous level's ids.
- The URL carries the drill state (`r`, `p`, `m`, `b`), so every view is
  linkable and browser back works. `lib/atlas.ts` converts the boundary files'
  9-digit ids to the API's 10-digit PSGC codes by left-padding one zero and
  leaves 10-digit ids unchanged; preserve leading zeros when changing that
  mapping.
- Boundary files live in `public/atlas/geo/` (`country.json`, `index.json`,
  `r/`, `p/`, `m/`). Their attribution is PSA / NAMRIA (CC BY-IGO), via OCHA
  COD-AB and philippines-json-maps (MIT); keep it in the panel when changing
  the source. `d3-geo` treats rings as spherical polygons, so the loader rewinds
  the RFC 7946 rings (exterior clockwise, holes counter-clockwise) before
  projecting.
- Shapes stay keyboard-operable, and marker layers stay out of shape pointer
  targeting. Facility markers start on and can be toggled. Region and province
  views draw their parent boundary as light context so the selected area keeps
  its geographic setting. A municipality view draws its barangays from
  `m/{municipality}.json`; selecting one sets `b`, frames that barangay, and
  filters facilities with the API's `barangay_code`.
- The panel reads `/v1/statistics` at national level and category totals plus
  recent compact facilities below it. Missing data stays missing; never fill a
  category or area from an assumption. If a hand-written `b` is not in the
  loaded municipality, the client clears it without discarding the parent link.
- `e2e/atlas.spec.ts` covers the five-level drill-down, barangay selection and
  reset, marker selection, both modes, satellite tile failure, and the
  390 px mobile layout.

### Basemaps

Facility-profile location maps still use MapLibre with `BASEMAP_STYLE` from
`apps/website/src/lib/map-style.ts`. MapLibre's worker is copied by
`apps/website/scripts/copy-maplibre-worker.mjs`; `configureMapLibreWorker()` must run before
creating a map.

```bash
NEXT_PUBLIC_MAP_TILE_URL=https://tiles.example.com/{z}/{x}/{y}.png
NEXT_PUBLIC_MAP_TILE_ATTRIBUTION=© Example Maps
NEXT_PUBLIC_MAP_TILE_MAXZOOM=20
NEXT_PUBLIC_SATELLITE_TILE_URL=https://imagery.example.com/{z}/{y}/{x}
NEXT_PUBLIC_SATELLITE_TILE_ATTRIBUTION=Imagery © Example
```

The local defaults are attributed OpenStreetMap raster tiles for profile maps
and Esri World Imagery for satellite mode; use licensed providers before launch
See [ADR 0006](decisions/0006-basemap-provider.md). The CSP allows the configured
tile origins.

## 5. Facility profile

The profile joins three API calls: facility detail, change history, and attribute assertions. Health facilities add a fourth call for licences; schools do not, because the canonical facility detail already embeds the school profile. Each optional call degrades independently. It presents, in order: a health-only "Before you go" action summary (published accreditation phones, bed capacity labelled by source, recorded-point directions, and the call-ahead notice); identity/classification badges; address and geography; synthetic/quality warnings; registry classification; roles and services; location and precision with a map only when coordinates and known precision exist; campus hierarchy (parent and children, when present); typed school or health information; licences and accreditations with validity; source evidence; assertions and history; correction route. The campus hierarchy section links each relative to its own profile and labels it as a linked facility, not a merged record. When the parent carries public CHED, DepEd, DOH, or DOE references, the child shows them as inherited registry identifiers with a note that they belong to the parent and are not assertions about the child. Directory cards and the recently updated list show a "Part of" link to the parent before the profile is opened. In the school profile, a child with no own CHED or DepEd value shows the parent's identifier as inherited, labeled with a link to the parent; when neither the child nor the parent has a DepEd school ID, the row says so rather than implying an inherited value.

Rules: never imply operational status from registry presence, licensure, or accreditation; never infer government ownership from a government publisher; show precision and method next to the map; keep `updated_at` distinct from source dates; never expose reviewer names/notes, personal contacts, or restricted source evidence. A parent and its children stay individually visible in the directory and map; do not collapse a child into its parent or hide either side of the hierarchy.

When `NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED=true`, the profile also mounts an opt-in "suggest a correction" client form (in `components/`, rendered from `app/facilities/[id]/page.tsx`) that posts to `POST /intake/corrections`; the only write surface, separate from the read-only `/v1` API. The form accepts only the allowlisted classification attributes and an optional official evidence link, never names, coordinates, or personal data; it shows Turnstile when `NEXT_PUBLIC_CORRECTION_TURNSTILE_SITEKEY` is set. A submission creates an internal `pending` suggestion; it does not edit the record, and the profile still never shows reviewer names or notes. The form is hidden by default. See [Public API](api.md) §12 and [ADR 0010](decisions/0010-correction-intake-and-safe-application.md).

## 6. Data, source, and methodology pages

`/data` lists every dataset with agency, latest release, reference period, parsed rows, redistribution status, publication status, and synthetic labelling. `/data/[dataset]` uses a two-panel catalogue layout: an overview card (full-width title, concise registry-owned description, then publisher, category, resource count, recorded total size, last updated, tags, and a license row only when a licence identifier is recorded) followed by a paginated Resources table (name, format, size, description, actions) built from `GET /v1/source-releases`. Rights basis, attribution, personal-data status, provenance, SHA-256, and gaps stay on the page below those panels. Describe actual state: if no release exists, say so; omit sizes, licences, and download affordances that the API does not supply rather than inventing them.

`/methodology` explains the pipeline in public language. Its copy lives in `lib/methodology.ts`; the page reads `/v1/statistics` and `/v1/sources` for the figures at the top and says so when the API is offline. The code map links each rule to its module. Keep the stage guardrails, keyboard-scrollable tables, limits and record-checking walkthrough when you revise it. [Ingestion](ingestion.md), [Data policy](data-policy.md) and [Methodology](methodology.md) own the detail; the page follows them.

`/api` is the human-readable entry to the public contract. It links to the interactive docs and OpenAPI document, shows the base URL and a copyable curl request, and provides a searchable endpoint catalogue in `components/api-reference.tsx`. The catalogue is a navigation aid: endpoint paths, descriptions, and examples live in `lib/api-endpoints.ts`, while OpenAPI remains the contract. The page keeps the `#examples` and `#openapi` anchors used by the footer and landing page.

`/mcp` is the human-readable entry to the read-only MCP adapter described in [MCP](mcp.md). It shows stdio and Streamable HTTP client configuration, the curated tool list with the API path each tool calls, result-reading rules, and configuration defaults. The tool list on the page is documentation only; `packages/mcp/philfacilities_mcp/tools/` owns the tool surface and the contract test keeps its paths aligned with OpenAPI.

## 7. Styling and components

- Global tokens and base styles: `apps/website/src/app/globals.css`. The theme is the GOV.UK Design System (BetterGov.ph type families — Figtree, Inter, JetBrains Mono — self-hosted in `public/fonts/`, GOV.UK Frontend functional colours, widened 1440px width container, yellow focus states) translated onto the existing token names.
- UI primitives: `apps/website/src/components/ui/`, styled as GOV.UK button/tag/input/notification-banner equivalents over shadcn structure.
- Use `container-page`, `eyebrow` (GOV.UK caption), and token utilities rather than new hardcoded palettes.
- Keep square corners (`--radius-*: 0`) and borders/rules instead of drop shadows; the only shadows are the GOV.UK button edge and focus states.
- The global header is `SiteHeader` (single blue bar: PF wordmark left, white nav items right, phase banner below); do not replace it with a dashboard sidebar.
- New interactive primitives must keep accessible behavior (GOV.UK focus states, labels, Escape, focus return).

See [Design system](design-system.md) for measured values and the change procedure. The 2026-12-03 [component audit](operations/evidence/2026-12-03-web-component-audit/README.md) records the previous theme's component boundaries and colour/vocabulary ownership.

## 8. Security and rendering constraints

- CSP is generated per request in `apps/website/src/proxy.ts` with a fresh nonce; the root layout awaits `connection()` so Next.js can attach it.
- Do not add a second CSP header in `next.config.ts`; multiple policies combine and can block nonce-bearing scripts.
- The policy allows only configured API, tile, and HMR origins; re-check after changing either provider.
- Security headers (`nosniff`, `DENY` framing, referrer and permissions policies) are in `next.config.ts`.
- Offline shell (PWA): when `NEXT_PUBLIC_PWA_ENABLED=true` (build flag, default off), a service worker (`public/sw.js`, scope `/facilities/`) precaches only the `/saved` and `/emergency` pages and caches `_next/static` assets. It **never** caches `/facilities/api/*` or `/v1/*` traffic — facility data stays `no-store` and is re-checked on the next visit. Rollback: unset the flag; the registration component then unregisters the worker and clears its caches. The manifest (`src/app/manifest.ts`) reuses the existing SVG icon.
- The app is read-only by default: it accepts no user-generated content and writes nothing to the API. The sole exception is the opt-in correction form on the facility profile, enabled with `NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED`, which posts an anonymous report to `POST /intake/corrections` outside `/v1`. It collects no personal data, posts only allowlisted attributes, and a submission creates an internal `pending` suggestion that never changes public data without review. There are no authentication flows. Reviewer names, notes, and evidence are never rendered.

## 9. Accessibility and responsiveness

Target WCAG 2.2 AA using GOV.UK Frontend focus states: focused text (yellow fill, black text, double shadow) for links/buttons, inset-shadow focus for form controls, double-ring focus for scrollable table regions; skip link, landmarks, meaningful headings, page titles; service-navigation menu with `aria-expanded`/`aria-controls`, Escape to close, and focus return; keyboard-operable map filters and selection; no colour-only status; `prefers-reduced-motion` respected. Check layouts at 390, 768, 1024, 1440, and 1920 px.

Interface language: the header toggle switches UI chrome (navigation, Menu, Save/Saved, Compare, Near me, Find by service, Before you go) between English, Filipino, and Cebuano (`lib/i18n.ts`, persisted in `localStorage["pf_locale"]`, `document.documentElement.lang` updated). Facility names, source values, taxonomy labels, and emergency medical copy are never translated.

The E2E suite asserts the hydration marker (`<html data-hydrated="true">`) before typing into controlled inputs. Keep it; it prevents flaky tests.

## 10. Tests

```bash
pnpm lint
pnpm typecheck
pnpm build
pnpm --filter @philfacilities/website test:e2e
pnpm --filter @philfacilities/website capture:responsive
pnpm --filter @philfacilities/website check:responsive
```

`apps/website/e2e/app.spec.ts` covers search, filters, profiles, map mode switching, satellite tile failure, directory filters on the map, mobile navigation, accessibility (axe), CSP nonce, the same-origin API proxy, the root redirect, keyboard focus, responsive capture, and precision labels. `e2e/atlas.spec.ts` covers the `/map` drill-down, drill transitions without a rendering overlay, marker selection, 2D/satellite modes, cluster division on zoom, reset, and mobile layout. E2E defaults to the real local database; CI overrides fixture names/IDs for its synthetic demo. The 2026-12-03 [performance pass](operations/evidence/2026-12-03-web-performance/README.md) records the before/after measurements for streaming coverage, typeahead, satellite tiles, and the school-profile request reduction.

## 11. Environment

| Variable | Consumer | Notes |
|---|---|---|
| `API_BASE_URL` | Server components, same-origin proxy | Internal API origin |
| `NEXT_PUBLIC_API_URL` | Browser/map, CSP | Optional direct public API origin; leave unset to use the same-origin proxy |
| `NEXT_PUBLIC_SITE_URL` | Metadata/links | Canonical public origin |
| `NEXT_PUBLIC_MAP_TILE_URL` | Profile map, CSP | Tile template |
| `NEXT_PUBLIC_MAP_TILE_ATTRIBUTION` | Profile map | Required with a custom provider |
| `NEXT_PUBLIC_MAP_TILE_MAXZOOM` | Profile map | Optional max zoom |
| `NEXT_PUBLIC_SATELLITE_TILE_URL` | Satellite mode, CSP | Optional imagery tile template; defaults to Esri World Imagery |
| `NEXT_PUBLIC_SATELLITE_TILE_ATTRIBUTION` | Satellite mode | Required credit when a custom imagery provider is set |
| `NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED` | Profile intake form | Build flag; hides the correction form unless `true` (default off) |
| `NEXT_PUBLIC_CORRECTION_TURNSTILE_SITEKEY` | Profile intake form | Optional; shows Turnstile when set, paired with the API's server-side secret |
| `NEXT_PUBLIC_PWA_ENABLED` | Service worker registration | Build flag; registers the offline shell only when `true` (default off). Turning it off unregisters existing workers on next visit |

## 12. Common changes

| Change | Start here |
|---|---|
| Add a filter | API query → directory page → map page → E2E |
| Add a facility field | API schema → OpenAPI/client → profile/card → dictionary |
| Change map behaviour | `components/map/`, `lib/map-style.ts`, CSP origins |
| Change atlas behaviour | `components/atlas/`, `lib/atlas.ts`, `public/atlas/geo/`, `e2e/atlas.spec.ts` |
| Change navigation | `components/site-header.tsx` + responsive tests |
| Change visual tokens | `app/globals.css`, then [Design system](design-system.md) |
| Add a page | `app/<route>/page.tsx`, breadcrumbs, metadata, nav |
| Revise the methodology | `lib/methodology.ts` → `components/methodology/` → `app/methodology/page.tsx` → [Methodology](methodology.md) |
| Fix an API error state | `lib/api.ts`, the route's `try/catch`, shared `Alert` |
| Change the correction intake form | API §12 contract → profile component in `components/` → build flags in §11 → E2E |
