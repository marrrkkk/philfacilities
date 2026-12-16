# Pasilidad-inspired consumer layer for PhilFacilities — design

> **Status:** Approved direction (2026-12-16): Approach A — add a consumer layer
> inside PhilFacilities. No new app, no wholesale copy of Pasilidad PH.
> **Prior art studied:** https://pasilidad-ph.vercel.app/ (browsed live 2026-12-16):
> Directory, GIS Map + OSRM routing, First Aid, Admin, mobile Settings/PWA.
> Pasilidad itself credits “DOH NHFR (Sept 2026 via PhilFacilities)” — it is a
> downstream client of this registry, so the gap is presentation, not provenance.

## 1. Intent and why now

PhilFacilities is the canonical, source-linked registry: provenance, rights
gate, OpenAPI contract, API/MCP/bulk clients, atlas map, GOV.UK-style website.
A person who needs dialysis, a CT scan, an animal-bite center, or the nearest
24/7 ER today must translate that need into registry vocabulary
(`type=health_facility&subtype=DIALYSIS_CENTER`) themselves, then read a
provenance-first profile with no call/route/save action.

Pasilidad wins that 30-second job with: capability-first search (“Find by
service”, 27 service chips, example queries like “dialysis Cebu, dog bite”),
explicit available/limited/none capability lists, a “Before you go” panel
(phone, hours, what to bring, beds, verified date), per-card Route/Map/Save/
Compare, GPS routing with travel times, a saved “Emergency List” that works
offline (PWA), First Aid topics that deep-link to capable facilities, and
EN/Tagalog/Cebuano UI.

Goal: give PhilFacilities the same consumer affordances **without giving up**
what makes it trustworthy — per-record source evidence, missing ≠ false,
coordinate precision with every point, shareable URL filters, and the rights
publication gate.

## 2. Goals / non-goals / anti-goals

Goals:

1. A patient-language “Find by service” entry point (home + directory) built
   first only from filters the API already supports, then — gated by an audit —
   from a real capability vocabulary.
2. An actionable “Before you go” summary at the top of health profiles:
   source phone (when published), directions (only with known-precision
   coordinates), beds/coverage *labelled by source and date*, and a plain
   “registry record ≠ open now; call ahead” notice.
3. Save/shortlist and compare, client-side only, with no account and no
   staleness: saved entries store identifiers only and are re-fetched.
4. “Near me” using the existing `/v1/facilities/nearby` endpoint, fixed to
   return distance, with GPS-denied behaving as “no change”.
5. Emergency topic pages (3 to start) that link to capability-filtered
   results and say honestly what PhilFacilities does **not** record
   (e.g. antivenom stock, scanner uptime) instead of curating certainty.
6. Visible correction/suggestion routes, EN/FIL/CEB UI chrome, and an
   offline-capable saved list (app shell only — never facility API data).

Non-goals:

- No ratings, comments, photos, or user accounts (Pasilidad has them;
  PhilFacilities deliberately does not publish UGC).
- No live routing engine, turn-by-turn directions, or travel-time promises
  in v1; external directions links and straight-line distance only.
- No Android APK. Web/PWA install only.
- No visual rebrand: GOV.UK design system (`globals.css` tokens, square
  corners) stays. Steal information hierarchy, not Pasilidad’s emerald skin.
- No change to ingestion, matching, fusion, or the publication gate except
  where the capability audit proves a published field should be filtered on.

Anti-goals (must never happen):

- Presenting “not recorded” as “not available”, or “available in a 2025
  registry row” as “open now”. Registry presence, licensure, and PhilHealth
  accreditation are not operational status.
- Inferring a capability (ER, ICU, MRI) from a hospital level or subtype.
- Caching facility data in a service worker or `localStorage` snapshot that
  can outlive the record (including after a merge/slug redirect).

## 3. Ground truth found in this codebase (2026-12-16)

- Health subtypes already exist in `taxonomy.py` (`HOSPITAL`, `DIALYSIS_CENTER`,
  `BLOOD_CENTER`, `BIRTHING_HOME`, `LABORATORY`, `CLINIC`, …) and the directory
  already filters by `subtype` via URL (`apps/website/src/app/directory/page.tsx`).
- NHFR adapter maps 45 source types to subtypes and retains the exact source
  value as `facility_type_detail` (`apps/ingestion/.../adapters/doh_nhfr.py`):
  e.g. “Animal Bite Treatment Center” → subtype `CLINIC` (exact value kept in
  `facility_type_detail`); “Blood Service Facility” → `OTHER_HEALTH_FACILITY`
  (taxonomy’s `BLOOD_CENTER` is currently unused for NHFR).
- NHFR “Service Capability” was parsed (`service_capability`), but migration
  `0017_health_profile_nhfr` **dropped `service_capability_level` because it was
  empty for every published health profile**. No capability filter may be
  promised until a fresh audit of the current release proves a signal exists.
- Public health detail (`HealthDetailResponse`) carries licences and
  accreditations; `AccreditationOut.telephone/email/street_address` are the
  only published phone fields (contact/service/role collections were removed
  from the public schema — `docs/api.md` §detail). A `tel:` action therefore
  uses deduplicated accreditation telephones only, labelled by source.
- `/v1/facilities/nearby` exists (≤50 km, KNN-ordered) but `NearbyResponse`
  drops the computed distance — results are ordered, distance is not returned.
- Search intent already detects category words (“hospital”, “clinic”, “rhu”)
  and place names as removable chips (`search_query.py`, `ignore_intent` in
  URL). Service words (“dialysis”, “animal bite”) are not intent yet.
- Correction intake exists but is hidden by default
  (`NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED`, profile-only, allowlisted
  attributes, internal `pending`, never edits public data — ADR 0010).
- Website has no unit-test runner: Playwright e2e (`apps/website/e2e/*.spec.ts`),
  `lint`, `typecheck`, build, and responsive capture/check scripts are the gates.
  Next.js is 16.4.6 — per `apps/website/AGENTS.md`, read
  `node_modules/next/dist/docs/` before writing route/component code.
- Site is served under `basePath: "/facilities"`; `next/link` applies the
  prefix, plain anchors/`next/image` must include it explicitly.

## 4. Approaches considered

**A. Consumer layer inside PhilFacilities (chosen).** Add Phases 0–3 below to
the existing Next.js site + FastAPI contract. Provenance stays attached to
every claim; one brand; each phase ships alone. Cost: GOV.UK restraint makes
the emergency surface less theatrical than Pasilidad’s — acceptable.

**B. Separate health app consuming the public API** (the Pasilidad model).
Faster to experiment, honest separation of medical-advice liability — but
splits audience, duplicates search/map, and Pasilidad already occupies it.
Rejected for now; the emergency-pages gate (named reviewer) keeps B possible
later as a promotion, not a fork.

**C. Copy Pasilidad wholesale into the website.** Rejected: loses
multi-category mission, shareable URLs, rights/provenance discipline, and
imports curated capability certainty PhilFacilities cannot evidence.

## 5. Design (phased; each phase independently shippable)

### Phase 0 — Capability audit gate (no UI promises)

Audit the current published NHFR + PhilHealth data for capability-like
signals, with fill ratios (reuse the `/v1/fields` field-coverage definitions):
`facility_type_detail` values, subtype mapping gaps (`BLOOD_CENTER`,
animal-bite detail), PhilHealth `provider_category`/`benefit_package`/
`accreditation_category`, NHFR `licensing_status`, and the raw preserved
“Service Capability” column. Output: `var/reports/` report + ADR 0017 listing,
per candidate capability, the exact source field(s), publication/rights
status, fill ratio, and whether the source ever encodes *absence*.

Gate rule: a capability ships only if (a) a rights-cleared published field
states it, and (b) its definition can be written without inference. Explicit
negatives ship only if a source states absence; otherwise UI state is
“Not recorded”. If the audit fails beyond existing subtypes, Phase 3 descopes
to subtype chips only (already delivered in Phase 1) and stops.

### Phase 1 — P0 website-only (no API change)

1. **Find by service.** New `lib/health-services.ts` vocabulary mapping plain
   labels (“Dialysis”, “Birthing home”, “Blood service”, “Laboratory”,
   “Hospital”) to existing `type`+`subtype` URL filters, with counts from
   `/v1/statistics` where available (never invented). Chips render on the
   home page entry points and at the top of the directory (both landing and
   results states), preserve other active filters/region, and remain plain
   anchor links so results stay shareable/reloadable. Animal-bite/antivenom/
   ICU/MRI chips are **not** shipped in Phase 1 — no exact existing filter.
2. **Before you go.** Health profiles gain a summary section *above*
   `HealthProfile` details: address (source text), deduplicated `tel:` links
   from accreditations (labelled “Phone from PhilHealth accreditation record,
   as of …”), beds (health profile or accreditation, labelled), coverage
   (accreditation authority + valid-until), PSGC + coordinates with precision
   label, and a Directions link **only** when coordinates exist and precision
   is not `unknown` (same rule as `LocationGeography`). Copy states registry
   ≠ real-time availability. Non-health profiles unchanged.
3. **Saved list.** Client island `SaveFacilityButton` on cards/profile;
   store `{id, slug, displayName, savedAt}` only in
   `localStorage["philfacilities_saved_facilities_v1"]`. New `/saved` page
   re-fetches each by slug/id (following canonical redirects), groups
   missing/redirected entries with a notice + remove action, and degrades to
   an honest empty state. No facility payload is ever persisted.
4. **Compare.** `?ids=` (max 3) on a new `/compare` page reusing existing
   detail APIs; client toggle on cards/profile stores ids only, links to
   `/compare`. Unknown ids render a per-column notice, never fabricated rows.

### Phase 2 — Near me (small API fix + UI)

Add `distance_m` to nearby results: new `NearbyItem` schema extending
`FacilitySummary`, populated from the existing KNN `distance`, regenerated
OpenAPI/client, MCP tool passthrough checked. Directory gains a “Near me”
client button: `navigator.geolocation` → `lat/lon/radius_m` URL params →
server calls `listNearby`, renders cards with straight-line distance
(“≈ X km straight-line from your location, from recorded point (precision)”).
Denied/timeout/unavailable leaves current results untouched with a notice;
coordinates are never persisted server-side. This is distance, not a route
or travel time — no OSRM in v1.

### Phase 3 — Capability vocabulary in the contract (audit-gated)

Add audited capability codes to `taxonomy.py` (the single vocabulary owner)
with labels; expose via `/v1/taxonomy`; add a `capability` filter to list/map/
nearby through the existing `facility_conditions` path; add field-coverage
entries in `services/field_coverage.py`; extend search intent so audited
service words (“dialysis”, “animal bite” if audited) become removable applied
chips with `ignore_intent` parity (ambiguous → suggested chip only).
Profile capability panel renders four states — `available`, `limited`
(only if source encodes schedules), `not_available` (only if source states
absence), `not_recorded` — grouped, each row citing source + as-of date, with
the Pasilidad lesson copied in spirit: *list what is recorded as absent too,
so nobody wastes a trip* — but never invent the absence.

### Phase 4 — Emergency pages (review-gated)

`/emergency` index + `/emergency/[slug]` for exactly three topics to start:
animal bite/rabies, snakebite, and chest pain/stroke. Content lives in
`lib/emergencies.ts` as typed, source-cited steps (DOH/RITM/Philippine Red
Cross/WHO references with URLs), severity label, and a CTA to the audited
directory/map filter. Where PhilFacilities records no capability (antivenom
stock), the CTA says so and routes to the closest honest proxy (hospitals
with 24/7-capable records) plus “call ahead” and official hotlines
(911, Red Cross 143, Poison Control, RITM) as published numbers — each number
source-cited in the content file, verified at review. Nav link in
`site-header.tsx` stays hidden until a named reviewer sign-off is recorded in
`docs/operations/evidence/`; the page itself carries a “Reviewed …” line.

### Phase 5 — Access and feedback

- **Suggest visibility (existing intake only):** enable
  `NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED` in the deploy config, add
  “Suggest a correction” entry points on profile record-care and directory
  intro. Suggest-a-new-facility is a separate write surface: explicitly
  deferred pending its own privacy/rights design (Phase 5b, not in this plan’s
  commit path).
- **EN/FIL/CEB chrome:** `lib/i18n.ts` dictionary for UI chrome only
  (nav, buttons, emergency headings); header toggle persists
  `localStorage["pf_locale"]`, sets `document.documentElement.lang`.
  Facility names, source values, taxonomy labels stay as published.
- **Offline saved list (PWA):** `manifest.webmanifest` + service worker
  precaching app shell, `/saved`, `/emergency` only. Runtime cache must
  exclude `/facilities/api/*` and all facility API traffic (no-store rule),
  CSP `worker-src` updated in `proxy.ts`. Behind an env flag; rollback =
  unregister. If Playwright offline tests flake against the nonce CSP, stop
  and descope to “saved list works from browser cache of the page” rather
  than weakening CSP.

### Phase 6 — Docs, evidence, rollout

Same-change doc updates per repo rule: `docs/web.md` (routes, saved/compare/
nearby/emergency, PWA limits), `docs/api.md` + `docs/data-dictionary.md`
(capability semantics, 4-state rule, nearby distance), `docs/decisions/0017-*`
+ index, `docs/operations/evidence/` dated entry with responsive captures.
Rollout order: Phase 1 → 2 → 3 (gate) → 4 nav (review gate) → 5 config flags.
Each phase ends with `just check` (or the plain commands in `docs/testing.md`),
website lint/typecheck/build/e2e/responsive checks, and axe-clean new pages.

## 6. Constraints carried into every task

- Preserve source values/raw releases; publish only after a recorded rights
  decision. `taxonomy.py`/`rights.py` own vocabularies; OpenAPI is the contract.
- Missing ≠ zero/false/inactive/closed. Capability “not recorded” is a
  first-class state. Registry/licensure/accreditation ≠ operational status.
- PSGC codes are strings (leading zeros). Coordinate precision + method
  travel with every point; no building-pin promotion of centroids/unknowns.
- No auto-merge; synthetic labelled; reviewer identities/notes never rendered;
  no personal data (phones shown only when already in a published
  accreditation record, institutional channels only).
- GOV.UK tokens from `globals.css` only; no new palette/fonts/shadows;
  WCAG 2.2 AA, keyboard-operable, `prefers-reduced-motion` respected;
  check 390/768/1024/1440/1920.
- Read the Next.js 16 docs in `node_modules/next/dist/docs/` before coding.
- `basePath "/facilities"`: `next/link` for routes; prefix plain anchors.
- Facility data is never cached indefinitely (server `no-store`; browser
  cache for reference data only per `docs/web.md` §2) — saved/compare/offline
  designs above obey this by storing identifiers, not payloads.
- Every task: tests in the same change + doc updates in the same change.
  Generated reports → `var/reports/`, never `docs/`.

## 7. Success criteria

- A visitor can, from the home page, reach dialysis/birthing/blood-service
  facilities in their region in ≤2 clicks, with a shareable URL throughout.
- A health profile answers “call / get directions / save” without scrolling
  past provenance, and never implies a service is open now.
- Near-me results show honest straight-line distance; denied GPS changes
  nothing.
- Capability claims, where shipped, each trace to a published source field
  + date; “not recorded” renders distinctly from “not available”.
- Emergency pages are source-cited, reviewer-signed, and honest about
  unrecorded capabilities (antivenom stock).
- `just check`, website lint/typecheck/build/e2e/responsive all green;
  docs updated in the same commits.
