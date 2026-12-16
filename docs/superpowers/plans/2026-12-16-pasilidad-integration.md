# Pasilidad-inspired Consumer Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Pasilidad PH’s consumer affordances (find-by-service, before-you-go actions, save/compare, near-me, audited capabilities, emergency topics, suggest/i18n/offline) to PhilFacilities without weakening its provenance, rights, or missing≠false rules.

**Architecture:** Phased, independently shippable slices on the existing stack. Phase 1 is website-only using existing subtype filters. Phase 2 fixes `/v1/facilities/nearby` to return distance. Phase 3 (capability vocabulary) and the Phase 4 emergency nav link are **gated**: an audit (Phase 0) and a named medical-content review respectively must pass first, or the task stops and reports. Canonical data, publication gate, OpenAPI, MCP, and GOV.UK design remain untouched except where a task explicitly extends them.

**Tech Stack:** Next.js 16.4.6 (App Router, `basePath "/facilities"`), TypeScript, Tailwind/shadcn primitives, FastAPI + SQLAlchemy/PostGIS, pytest (root `tests/` + `apps/api/tests/integration/`), Playwright e2e, `just openapi-export` + `just typegen` for the contract.

**Spec:** `docs/superpowers/specs/2026-12-16-pasilidad-integration-design.md`

## Global Constraints

- Preserve source values and raw releases; publish only after a recorded rights decision. `packages/core/philfacilities_core/domain/taxonomy.py` and `rights.py` own vocabularies/rights; `packages/api-client/openapi.json` is the API contract — regenerate with `just openapi-export` then `just typegen`, never hand-edit generated files.
- Missing ≠ zero, `false`, inactive, or closed. Capability states are exactly `available` / `limited` / `not_available` / `not_recorded`; `not_available` only when a source states absence.
- Registry presence, licensure (DOH), or accreditation (PhilHealth) is **not** operational status. UI copy must say “call ahead” wherever actions are shown.
- PSGC codes are strings; keep leading zeros. Every point carries precision + method; never render a directions link or building pin for `precision === "unknown"` (same rule as `LocationGeography`).
- Never auto-merge; synthetic stays labelled; reviewer names/notes never rendered; phones shown only from already-published institutional accreditation records.
- GOV.UK design tokens only (`apps/website/src/app/globals.css`); square corners; no new palette/font/shadow. WCAG 2.2 AA, keyboard-operable, `prefers-reduced-motion`; verify 390/768/1024/1440/1920.
- **This repo’s Next.js is 16.4.6, not training-data Next.** Before writing any route/component code, read the relevant guide in `apps/website/node_modules/next/dist/docs/`.
- `basePath "/facilities"`: use `next/link` (prefix automatic); prefix plain anchors/`next/image` explicitly.
- Facility data is never cached indefinitely (`docs/web.md` §2). Client persistence stores **identifiers only** (`id`/`slug`), never facility payloads. Service worker must exclude all API traffic.
- Every task includes its tests and its doc updates in the same change. Generated reports go to `var/reports/`, not `docs/`.
- Work on branch `feat/pasilidad-consumer-layer`; commit per task with conventional messages (`feat(web): …`, `feat(api): …`, `docs(web): …`).

## Review Focus

- **Emergency user misreads “Not recorded” as “Not available”** (or the reverse) and travels to the wrong facility — capability panel must render the four states distinctly with source + as-of date; pinned by Task 7 e2e/unit assertions and Task 3 copy test.
- **Centroid promoted to a pin:** directions/near-me implying building-level precision from a barangay centroid — pinned by Task 3 (no directions link for `unknown` precision) and Task 6 (distance labelled straight-line from recorded point).
- **GPS denied/timeout breaks the directory** or silently drops current filters — pinned by Task 6 e2e with `geolocation` permission denied and granted.
- **Stale saved/compare entries after a merge/slug redirect:** saved list must re-fetch by identifier, follow the canonical redirect, and flag vanished records instead of rendering stored payloads — pinned by Task 4 e2e.
- **Service search intent applied silently:** “dialysis Cebu” must surface a removable chip with `ignore_intent` parity, ambiguous matches suggested-only — pinned by Task 7 tests in `tests/test_search_query.py` style.
- **Service worker caches facility API responses** (stale/closed facilities offline; CSP nonce breakage) — pinned by Task 11 offline Playwright test asserting API traffic is NetworkFirst/no-store and the page still hydrates.

---

## Phase 0 — Audit gate

### Task 1: Capability signal audit + ADR 0017

**Files:**
- Create: `apps/ingestion/scripts/capability_audit.py`
- Create: `var/reports/capability-audit-2026-12-16.md` (generated, uncommitted)
- Create: `docs/decisions/0017-health-capability-signals.md`
- Modify: `docs/decisions/README.md` (index row, following existing format)
- Test: `apps/ingestion/tests/test_capability_audit.py`

**Interfaces:**
- Produces: `capability_audit.py` with `summarize(rows: list[dict]) -> list[dict]` (per-candidate non-null count, total, fill ratio, encodes-absence flag) and `main() -> int` printing the Markdown report table: candidate capability → source field(s) → published? (rights) → non-null count → total → fill ratio → encodes absence? (yes/no + evidence).
- Produces (consumed by Tasks 7–8): the ADR’s approved capability list. If a candidate is not in the ADR list, later tasks must not ship it.

- [ ] **Step 1: Inspect the signals before writing code.** Read `FACILITY_SUBTYPES` and `_record_from_raw` in `apps/ingestion/philfacilities_ingest/sources/adapters/doh_nhfr.py` (lines 117–243), migration `0017_health_profile_nhfr.py` (why `service_capability_level` was dropped), `HEALTH_FACILITY` subtypes in `taxonomy.py:358-375`, and `AccreditationOut` in `apps/api/philfacilities_api/schemas/facilities.py:105-122`. Note specifically: “Animal Bite Treatment Center” → `CLINIC` subtype with exact value in `facility_type_detail`; “Blood Service Facility” → `OTHER_HEALTH_FACILITY` despite `BLOOD_CENTER` existing.
- [ ] **Step 2: Write the failing test.** `test_capability_audit.py` builds a tiny in-memory list of raw NHFR-shaped dicts (using the keys in `_record_from_raw`) and asserts `summarize(rows)` returns per-field non-null counts and fill ratios, and that `service_capability` with all-empty values reports ratio `0.0` — not an error.
- [ ] **Step 3: Run it; expect FAIL** (`ModuleNotFoundError`).
  Run: `uv run pytest apps/ingestion/tests/test_capability_audit.py -q`
- [ ] **Step 4: Implement `capability_audit.py`** reading the latest preserved NHFR release under `var/raw/` plus published counts via the field-coverage definitions in `apps/api/philfacilities_api/services/field_coverage.py`. Candidates, exactly: `facility_type_detail`, `facility_subtype`, NHFR raw `service_capability`, `licensing_status`, PhilHealth `provider_category`, `benefit_package`, `accreditation_category`. For each: count, fill ratio, whether any source value encodes absence.
- [ ] **Step 5: Run the audit against the real release; write `var/reports/capability-audit-2026-12-16.md`.** Record the numbers; do not tune thresholds after seeing them.
- [ ] **Step 6: Write ADR 0017** (`docs/decisions/0017-health-capability-signals.md`, following the format of `0016-*.md`): decision = approved capability codes with exact source-field definitions, or “no new capability vocabulary; subtype chips only” if the audit fails. Explicitly decide: (a) whether `BLOOD_CENTER` remap or `facility_type_detail`-based signal is used for blood service; (b) whether animal-bite is filterable exactly; (c) whether any absence is ever stated by a source. Update `docs/decisions/README.md` index.
- [ ] **Step 7: Run tests; commit.**
  Run: `uv run pytest apps/ingestion/tests/test_capability_audit.py -q`
  ```bash
  git add apps/ingestion/scripts/capability_audit.py apps/ingestion/tests/test_capability_audit.py docs/decisions/
  git commit -m "docs(decisions): audit health capability signals for consumer search"
  ```
- [ ] **GATE:** If ADR 0017 approves no capability beyond existing subtypes, Tasks 7 and the capability CTA in Task 8 are descoped (stop; report). Tasks 2–6, 8 (honest-proxy CTAs), 9–12 proceed.

## Phase 1 — P0 website-only (no API change)

### Task 2: Find-by-service chips (home + directory)

**Files:**
- Create: `apps/website/src/lib/health-services.ts`
- Create: `apps/website/src/components/directory/health-service-chips.tsx`
- Modify: `apps/website/src/app/page.tsx` (entry-points area; add a “Find by service” group linking into `/directory`)
- Modify: `apps/website/src/components/directory/directory-intro.tsx` (render chips in landing state; in results state render only the active service as a removable chip, following existing intent-chip behaviour)
- Test: extend `apps/website/e2e/app.spec.ts`

**Interfaces:**
- Produces:
  ```ts
  export interface HealthService {
    code: string;        // stable slug, e.g. "dialysis"
    label: string;       // plain words, e.g. "Dialysis centers"
    description: string; // one plain sentence
    subtype: string;     // taxonomy HEALTH_FACILITY subtype code
  }
  export const HEALTH_SERVICES: readonly HealthService[];
  export function healthServiceHref(service: HealthService, current?: URLSearchParams): string;
  ```
- `healthServiceHref` returns `/directory?type=health_facility&subtype=<subtype>` and preserves `region_code` from `current` when present; it never carries `cursor`.
- Initial `HEALTH_SERVICES` (subtypes only, exact): Hospitals=`HOSPITAL`, Dialysis centers=`DIALYSIS_CENTER`, Birthing homes=`BIRTHING_HOME`, Blood centers=`BLOOD_CENTER`, Laboratories=`LABORATORY`, Clinics=`CLINIC`. No animal-bite/antivenom/ICU/MRI entries (no exact existing filter — see Spec §3).
- Consumes: existing `subtype` URL param handling in `app/directory/page.tsx` (no change needed there).

- [ ] **Step 1: Read the Next 16 docs** for server/client components in `apps/website/node_modules/next/dist/docs/` (chips are server-rendered plain anchors; no client JS needed).
- [ ] **Step 2: Write failing e2e assertions** in `app.spec.ts`: home page shows “Find by service” with a “Dialysis centers” link whose href resolves to `/facilities/directory?...subtype=DIALYSIS_CENTER`; directory landing shows the chips; with `?type=health_facility&subtype=DIALYSIS_CENTER&region_code=07` the active chip renders in results state. (Insert following the existing directory test patterns; assert the hydration marker first per `docs/web.md` §9.)
- [ ] **Step 3: Run it; expect FAIL.**
  Run: `pnpm --filter @philfacilities/website test:e2e e2e/app.spec.ts`
- [ ] **Step 4: Implement** `health-services.ts` + `health-service-chips.tsx` (GOV.UK `Tag`/link styling from existing components; counts only if already present in the page’s existing statistics payload — check `StatisticsOut` shape in `packages/api-client/src/schema.ts`; if subtype counts are absent, render **no counts**, never estimate).
- [ ] **Step 5: Wire into `app/page.tsx` and `directory-intro.tsx`.** Preserve current region filter when navigating from directory.
- [ ] **Step 6: Run e2e + typecheck + lint; commit.**
  ```bash
  pnpm --filter @philfacilities/website typecheck && pnpm --filter @philfacilities/website lint
  pnpm --filter @philfacilities/website test:e2e e2e/app.spec.ts
  git commit -m "feat(web): add find-by-service chips for health facilities"
  ```

### Task 3: “Before you go” panel on health profiles

**Files:**
- Create: `apps/website/src/components/facility/before-you-go.tsx`
- Modify: `apps/website/src/app/facilities/[id]/page.tsx:75-91` (mount after `FacilityHeader`, health only)
- Modify: `docs/web.md` §5 (profile order)
- Test: extend `apps/website/e2e/app.spec.ts`

**Interfaces:**
- Produces: `BeforeYouGo({ facility, health }: { facility: FacilityDetail; health: HealthDetailResponse | null })`.
- Directions URL (locked): `https://www.openstreetmap.org/directions?to=${latitude}%2C${longitude}` — rendered **only** when `latitude != null && longitude != null && precision !== "unknown"` (mirror `location-geography.tsx:10`).
- Phone links: deduplicated non-empty `accreditations[].telephone`, `href={`tel:${phone.replace(/\s+/g, "")}`}`, labelled “Phone (PhilHealth accreditation record, as of {source_as_of})”; omitted entirely when none published.
- Beds line: `health.facility.health.bed_capacity` else first accreditation `bed_count`, each labelled with its source; “Not recorded” when both null — never `0`.
- Copy (locked meaning): “This is a registry record linked to published sources. It does not confirm the facility is open or that a service is available today — call ahead.”

- [ ] **Step 1: Write failing e2e assertions:** on a fixture health profile with a published accreditation telephone, the panel shows a `tel:` link and the call-ahead notice; directions link present; on a fixture record with `precision: "unknown"` (or no coordinates), no directions link. Use existing synthetic fixtures only — never invent official records.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** `before-you-go.tsx` using `Section`/`DataRow` from `facility-doc.tsx`; GOV.UK button variants via `buttonVariants` patterns already in the codebase. Do not add new colours/shadows.
- [ ] **Step 4: Mount in `[id]/page.tsx`** only when `facility.facility_type === "health_facility"` (pass the already-fetched `health`).
- [ ] **Step 5: Update `docs/web.md` §5** profile order list in the same commit.
- [ ] **Step 6: Run e2e subset + typecheck + lint + responsive check; commit.**
  ```bash
  pnpm --filter @philfacilities/website test:e2e e2e/app.spec.ts
  pnpm --filter @philfacilities/website check:responsive
  git commit -m "feat(web): add before-you-go actions to health profiles"
  ```

### Task 4: Saved facilities list (identifiers only)

**Files:**
- Create: `apps/website/src/lib/saved-facilities.ts`
- Create: `apps/website/src/components/facility/save-facility-button.tsx`
- Create: `apps/website/src/app/saved/page.tsx`
- Modify: `apps/website/src/components/directory/facility-card.tsx` (save button beside “View profile”)
- Modify: `apps/website/src/components/facility/before-you-go.tsx` (save action, Task 3 file)
- Modify: `docs/web.md` (new `/saved` route row + §2 persistence note)
- Test: extend `apps/website/e2e/app.spec.ts`

**Interfaces:**
- Produces:
  ```ts
  export interface SavedFacilityRef { id: string; slug: string | null; displayName: string; savedAt: string }
  export const SAVED_KEY = "philfacilities_saved_facilities_v1";
  export function loadSavedFacilities(): SavedFacilityRef[];
  export function toggleSavedFacility(ref: SavedFacilityRef): SavedFacilityRef[];
  export function isSavedFacility(id: string): boolean;
  ```
  Storage is `localStorage` JSON array of refs **only** (no addresses, phones, coordinates, or payloads). Corrupt/non-array JSON → `[]`.
- `SaveFacilityButton({ facility }: { facility: { id: string; slug: string | null; display_name: string } })` — client island, `aria-pressed`, label toggles Save/Saved.
- `/saved` (server): for each ref, `getFacility(slug ?? id).catch(...)` → render `FacilityCard`; 404 → “No longer published” row with Remove (client); empty → honest empty state with link to `/directory`. Follows canonical slug redirects via the existing API behaviour (see comment in `[id]/page.tsx:53-58`).

- [ ] **Step 1: Write failing e2e:** save a fixture facility from its card → `/saved` lists it; reload → still listed and fresh from API; remove → empty state. Assert `localStorage` value contains only ref keys (no `address`/`telephone` substrings).
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** `saved-facilities.ts` + button (client; guard `typeof window`), card/profile wiring.
- [ ] **Step 4: Implement `/saved`** with per-ref fetch, `Promise.allSettled`-style independence (one bad ref never blanks the list).
- [ ] **Step 5: Update `docs/web.md`** routes table + §2: saved refs are identifiers; facility data is always re-fetched `no-store`.
- [ ] **Step 6: Run e2e + typecheck + lint; commit** `feat(web): add saved facilities list`.

### Task 5: Compare up to 3 facilities

**Files:**
- Create: `apps/website/src/lib/compare-facilities.ts`
- Create: `apps/website/src/components/facility/compare-toggle.tsx`
- Create: `apps/website/src/app/compare/page.tsx`
- Modify: `apps/website/src/components/directory/facility-card.tsx`, `before-you-go.tsx` (toggle mounts)
- Modify: `docs/web.md` (route row)
- Test: extend `apps/website/e2e/app.spec.ts`

**Interfaces:**
- Produces:
  ```ts
  export const COMPARE_KEY = "philfacilities_compare_ids_v1";
  export const COMPARE_MAX = 3;
  export function loadCompareIds(): string[];
  export function toggleCompareId(id: string): string[]; // no-op beyond COMPARE_MAX, order-stable, deduped
  ```
- `CompareToggle({ facilityId }: { facilityId: string })` client island; when ≥2 ids selected it renders a link to `/compare?ids=<csv>` (`aria-label="Compare selected facilities"`), else disabled-looking hint text “Select up to 3 to compare”.
- `/compare?ids=a,b,c` (server): slice to 3, `getFacility` (+ `getHealthDetail` when health) per id in parallel with independent catch; unknown id → column headed “Not found / no longer published” with the raw id, never fabricated data. Rows (existing fields only): type/subtype labels (taxonomy labels via `lib/taxonomy.ts` helpers already used by cards), ownership, geography, address, location precision, beds (health, source-labelled) or “Not recorded”, accreditation count, source count, canonical `updated_at`. Missing cell → “Not recorded”.

- [ ] **Step 1: Write failing e2e:** toggle compare on two fixture cards → compare link → `/compare?ids=…` renders both names and a “Not recorded” cell where a field is null; a bogus id renders the not-found column.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** storage helpers + toggle island.
- [ ] **Step 4: Implement `/compare`** reusing `FacilityHeader`-free plain table markup consistent with existing facility tables (`health-profile.tsx` table pattern).
- [ ] **Step 5: Docs + checks + commit** `feat(web): add facility comparison`.

## Phase 2 — Near me

### Task 6: nearby distance in API + “Near me” in directory

**Files:**
- Modify: `apps/api/philfacilities_api/schemas/facilities.py` (add `NearbyItem`; `NearbyResponse.items: list[NearbyItem]`)
- Modify: `apps/api/philfacilities_api/api/facilities.py:752-786` (carry KNN distance into response)
- Modify: `apps/api/philfacilities_api/schemas/__init__.py` (export `NearbyItem`, following existing export pattern)
- Regenerate: `packages/api-client/openapi.json`, `packages/api-client/src/schema.ts` (via just recipes)
- Modify: `apps/website/src/lib/api/api.ts` (add `listNearby`)
- Create: `apps/website/src/components/directory/near-me-button.tsx`
- Modify: `apps/website/src/components/directory/directory-intro.tsx`, `apps/website/src/app/directory/page.tsx` (near mode)
- Modify: `packages/mcp/philfacilities_mcp/tools/` (only if its nearby tool reshapes items — check its tests)
- Modify: `docs/api.md`, `docs/data-dictionary.md` (nearby distance semantics), `docs/web.md`
- Test: `apps/api/tests/integration/test_nearby_distance.py`; extend `apps/website/e2e/app.spec.ts`

**Interfaces:**
- Produces (API): `class NearbyItem(FacilitySummary): distance_m: float` — straight-line geography distance in metres from the *recorded point* to `center`. Ordering unchanged (ascending distance). `NearbyResponse.items` becomes `list[NearbyItem]` (additive field; existing clients ignore it).
- Produces (web): `listNearby(query: Query, init?: { signal?: AbortSignal })` → `GET /v1/facilities/nearby` returning `NearbyResponse` (generated type).
- Directory near mode: URL params `near=1&lat=<float>&lon=<float>&radius_m=<int>` (default `radius_m=5000`, capped by existing `max_nearby_radius_m` API-side 400 → caught and shown as notice). Page calls `listNearby` with current `type/subtype/region_code` filters forwarded; cards get a distance line supplied by the page (extend `FacilityCard` with optional `distanceLabel?: string` prop — default rendering unchanged).
- `NearMeButton` (client): on click → `navigator.geolocation.getCurrentPosition(success, error, { timeout: 8000 })`; success → navigate (via `router.replace`/anchor href built client-side) to same directory path with near params added and `cursor` removed; error/denied/unsupported → inline notice “Location unavailable — showing current results”, **no navigation, no URL change**.

- [ ] **Step 1: Write failing integration test** (fixture facilities): `test_nearby_returns_distance_ordered_ascending` asserts `distance_m > 0`, ascending order, `center` echo, and 400 `radius_too_large` still enforced above the cap.
- [ ] **Step 2: Run; expect FAIL** (`distance_m` missing).
  Run: `uv run pytest --require-integration apps/api/tests/integration/test_nearby_distance.py -q`
- [ ] **Step 3: Implement schema + endpoint.** In `facilities.py` nearby handler, select `nearest.c.distance` alongside `facility_id`, build `{facility_id: float}` map, pass into summaries via `build_summaries` zip — do not add distance to `FacilitySummary` itself. Export `NearbyItem`.
- [ ] **Step 4: Regenerate contract:** `just openapi-export && just typegen`; verify diff contains only the intended `NearbyItem`/`distance_m` addition. Run MCP tests if the nearby tool’s output schema is affected.
- [ ] **Step 5: Web client + near mode + button.** Distance label: `≈ ${(distance_m/1000).toFixed(1)} km straight-line · recorded point: {precisionLabel}`. Never call it travel time/route.
- [ ] **Step 6: E2e with Playwright geolocation:** granted (`geolocation` context permission + coordinates) → near results with distance labels; denied → notice, URL unchanged, previous results intact.
- [ ] **Step 7: Docs** (`docs/api.md` nearby row, `docs/data-dictionary.md` distance definition, `docs/web.md` directory §).
- [ ] **Step 8: Checks + commit** `feat(api): return distance_m from facilities nearby` and `feat(web): add near-me directory mode` (two commits).

## Phase 3 — Capability vocabulary (AUDIT-GATED by Task 1)

> **STOP RULE:** Implement only the capability codes listed in ADR 0017. If you
> cannot write a code’s definition as “source field X has value Y” from a
> rights-cleared published field, do not ship that code.

### Task 7: `capability` filter + taxonomy + search intent + profile panel

**Files:**
- Modify: `packages/core/philfacilities_core/domain/taxonomy.py` (add `HEALTH_CAPABILITIES` codes/labels + source-mapping constants beside existing vocabularies; update module docstring list at top)
- Modify: `apps/api/philfacilities_api/schemas/reference.py` (`TaxonomyResponse` gains `health_capabilities`), `apps/api/philfacilities_api/api/taxonomy.py` (`get_taxonomy` populates it)
- Modify: `apps/api/philfacilities_api/api/query.py` (`facility_conditions(...)` gains keyword `capability: str | None = None`)
- Modify: `apps/api/philfacilities_api/api/facilities.py` (list/map/nearby handlers accept `capability` and forward it)
- Modify: `apps/api/philfacilities_api/services/field_coverage.py` (capability field-coverage entries per ADR)
- Modify: `apps/api/philfacilities_api/services/search_query.py` (audited service phrases → `IntentFilter(field="capability", …)`; ambiguous phrases → `confidence="suggested"`)
- Modify: `apps/api/philfacilities_api/services/search.py` + `api/facilities.py` search path (apply active capability intent respecting `ignored_fields`, mirroring existing type/place intent)
- Create: `apps/website/src/components/facility/capability-panel.tsx`
- Modify: `apps/website/src/lib/health-services.ts` (chips now link `capability=` for audited codes; subtype links remain for non-audited)
- Modify: `apps/website/src/app/facilities/[id]/page.tsx` (mount panel for health, after `BeforeYouGo`)
- Regenerate: `packages/api-client/openapi.json`, `packages/api-client/src/schema.ts`
- Modify: `docs/api.md`, `docs/data-dictionary.md` (capability semantics: 4 states, source+date per row), `docs/web.md`
- Test: `tests/test_search_query.py` (extend), `apps/api/tests/integration/test_capability_filter.py` (create), e2e in `app.spec.ts`

**Interfaces:**
- Produces (core): in `taxonomy.py`, e.g. `HEALTH_CAPABILITY_LABELS: dict[str, str]` and the approved codes tuple, defined **exactly as ADR 0017 lists them** (no codes invented in code review).
- Produces (API): `capability` query param (single code per request in v1) on `/v1/facilities`, `/v1/facilities/map`, `/v1/facilities/nearby`; unknown code → existing validation-error shape, never silently unfiltered results.
- Produces (web): `CapabilityPanel({ facility, health })` rendering one row per ADR code applicable to health facilities: label, state badge (`Available`/`Limited`/`Not available`/`Not recorded`), source field name + as-of date; filter group heading: “Lists what the published sources record — including recorded absences — so you do not waste a trip. ‘Not recorded’ means no published source states it.”

- [ ] **Step 1: Re-read ADR 0017.** Write the code list into `taxonomy.py` verbatim from the ADR; if ADR approves nothing new, close this task as descoped (record in PR description) and skip to Task 8.
- [ ] **Step 2: Write failing tests.** (a) `test_search_query.py`: audited phrase (e.g. `"dialysis"` if approved) yields `IntentFilter(field="capability", confidence="applied")` and is removed by `ignored_fields`; ambiguous phrase yields `"suggested"`. (b) Integration: fixture facility with the ADR source value is returned by `?capability=<code>` and a facility lacking it is not; unknown code errors. (c) E2e: profile panel shows distinct `Not recorded` vs `Not available` (only if ADR says absence is ever stated — otherwise assert `Not available` never renders).
- [ ] **Step 3: Run; expect FAIL.**
- [ ] **Step 4: Implement taxonomy + `/v1/taxonomy` + `facility_conditions` filter** (filter on the same published-field condition the ADR defines, inside the publication gate — never on raw/restricted rows).
- [ ] **Step 5: Thread `capability` through list/map/nearby + search intent.** Reuse the existing intent-chip/`ignore_intent` machinery; do not add a second chip system.
- [ ] **Step 6: Regenerate contract** (`just openapi-export && just typegen`) and check MCP tool surface (add param only if the existing search tool exposes filters generically; otherwise leave MCP unchanged and note it).
- [ ] **Step 7: Web panel + chip retargeting + field-coverage + docs.**
- [ ] **Step 8: Full checks:** `uv run pytest tests/test_search_query.py apps/api/tests/integration/test_capability_filter.py -q` (integration needs `--require-integration`), e2e, typecheck, lint; commit `feat(api): add audited health capability filter` + `feat(web): show recorded health capabilities on profiles`.

## Phase 4 — Emergency pages (REVIEW-GATED nav)

### Task 8: Emergency topics with honest CTAs

**Files:**
- Create: `apps/website/src/lib/emergencies.ts`
- Create: `apps/website/src/app/emergency/page.tsx`
- Create: `apps/website/src/app/emergency/[slug]/page.tsx`
- Create: `apps/website/src/components/emergency/emergency-topic.tsx` (only if page files stay >~200 lines; otherwise keep in page)
- Modify: `apps/website/src/components/layout/site-header.tsx` (`links` array)
- Modify: `docs/operations/evidence/` (review evidence entry) + `docs/web.md`
- Test: `apps/website/e2e/emergency.spec.ts`

**Interfaces:**
- Produces:
  ```ts
  export interface EmergencyTopic {
    slug: string; title: string; severity: "critical" | "urgent";
    summary: string;
    steps: { text: string; sourceUrl: string }[];
    capabilityCta: { label: string; href: string }; // directory/map href built from Task 2/7 vocab
    notRecordedNote?: string; // e.g. antivenom stock
  }
  export const EMERGENCY_TOPICS: readonly EmergencyTopic[];
  export const EMERGENCY_HOTLINES: readonly { label: string; number: string; href: string; sourceUrl: string }[];
  ```
- Topics v1 (exactly these slugs): `animal-bite-rabies`, `snakebite`, `chest-pain-stroke`.
- CTAs: animal bite → audited filter if ADR 0017 approved it, else directory `q=animal+bite&type=health_facility` labelled honestly (“facilities whose published records mention animal bite”); snakebite → `type=health_facility&subtype=HOSPITAL` with `notRecordedNote: "Antivenom stock is not recorded in PhilFacilities. Call the hospital or RITM before travelling."`; chest pain/stroke → hospitals chip. Hotlines (911, Red Cross 143, Poison Control, RITM antivenom) only with `sourceUrl` to the publishing authority, verified in Step 3.
- **Content rule:** steps are authored from DOH/RITM/Philippine Red Cross/WHO guidance pages (URLs recorded per step). **Do not copy Pasilidad’s text** (licence unknown).

- [ ] **Step 1: Write failing e2e** `emergency.spec.ts`: `/emergency` lists 3 topics; snakebite page shows the not-recorded note and a CTA href containing `type=health_facility`; every step renders its source link; page shows “Reviewed {date}” line.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Source & review gate.** Author `emergencies.ts` from official guidance only; record reviewer name + date in `docs/operations/evidence/<date>-emergency-content-review.md`. **Do not add the nav link until this exists.** (If no reviewer is available, ship routes without the header link and stop — report blocked.)
- [ ] **Step 4: Implement pages** (server components; `metadata` per topic; breadcrumbs per existing pattern; links via `next/link` so basePath applies).
- [ ] **Step 5: Add header link** `links` in `site-header.tsx`: `{ href: "/emergency", label: "Emergency" }` after Map, only after Step 3 evidence is committed. Header link gets active state via existing `isActive`.
- [ ] **Step 6: Docs (`docs/web.md` routes) + e2e + axe (via existing e2e patterns) + responsive check; commit** `feat(web): add emergency topic pages linked to capable facilities`.

## Phase 5 — Access & feedback

### Task 9: Surface existing correction intake

**Files:**
- Modify: deploy env docs (`.env.example` files that document `NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED` / Turnstile keys — find via grep; set `=true` in the deployment environment, not in committed defaults)
- Modify: `apps/website/src/components/facility/profile-sidebar.tsx` (`RecordCareSection` — already the correction route; verify copy/link, no logic change)
- Modify: `apps/website/src/components/directory/directory-intro.tsx` (one-line “Know a change? Suggest a correction on a facility page.” linking to directory — no form duplication)
- Modify: `docs/web.md` §5/§8, `docs/operations.md` (env flag documented as on)
- Test: existing `apps/website/e2e/correction-intake.spec.ts` must stay green with flag on

**Interfaces:** No API change. Consumes existing `POST /intake/corrections` contract (docs/api.md §12) and `lib/intake.ts` gates.

- [ ] **Step 1: Inventory** current flag state in each deploy config (grep `NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED`); confirm API-side Turnstile secret pairing or absence is intentional.
- [ ] **Step 2: Enable the web flag in deployment config;** add the directory-intro pointer line.
- [ ] **Step 3: Run `correction-intake.spec.ts` + full e2e;** verify a submission still creates only an internal `pending` suggestion and public profile is unchanged.
- [ ] **Step 4: Docs + commit** `feat(web): surface correction intake in directory`.

> Explicitly deferred (not this plan): suggest-a-**new**-facility intake. It is a new write surface needing its own privacy/rights design and ADR; file as follow-up spec if wanted.

### Task 10: EN/FIL/CEB UI chrome (no data translation)

**Files:**
- Create: `apps/website/src/lib/i18n.ts`
- Create: `apps/website/src/components/layout/locale-toggle.tsx`
- Modify: `apps/website/src/components/layout/site-header.tsx` (mount toggle; nav labels from dictionary)
- Modify: `apps/website/src/app/layout.tsx` (initial `lang` from cookie if set — keep server-safe: default `en`, client toggle updates `document.documentElement.lang`)
- Modify: `docs/web.md` §9 (accessibility note)
- Test: extend `apps/website/e2e/app.spec.ts`

**Interfaces:**
```ts
export type Locale = "en" | "fil" | "ceb";
export const LOCALES: readonly Locale[];
export type UiKey = "nav_directory" | "nav_map" | "nav_emergency" | "nav_data" | "nav_methodology" | "nav_api" | "nav_mcp" | "nav_about" | "menu" | "save" | "saved" | "compare" | "before_you_go" | "find_by_service" | "near_me";
export const UI_STRINGS: Record<Locale, Record<UiKey, string>>;
export function t(locale: Locale, key: UiKey): string;
export const LOCALE_KEY = "pf_locale";
```
Scope lock: dictionary covers **only** the listed chrome keys. Facility names, taxonomy labels, source values, addresses are never translated or altered. Missing translation falls back to English (test asserts fallback, not blank).

- [ ] **Step 1: Write failing e2e:** toggle shows Tagalog nav label (provide the exact strings in the test from `UI_STRINGS`), `html[lang="fil"]`, persists across reload via `localStorage`; facility names unchanged.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** dictionary (translations reviewed by a Filipino/Cebuano speaker — record reviewer in the Task 12 evidence entry; do not machine-translate medical copy for emergency pages: emergency topic body stays English with a “Philippine emergency guidance (English)” note unless reviewed translations are supplied).
- [ ] **Step 4: Wire header toggle** (client island; keyboard-operable `<select>` or button group with `aria-pressed`, following existing primitive patterns; focus styles from design system).
- [ ] **Step 5: Checks + commit** `feat(web): add EN/FIL/CEB interface language toggle`.

### Task 11: Offline shell for saved/emergency (PWA, flag-gated)

**Files:**
- Create: `apps/website/src/app/manifest.ts`
- Create: `apps/website/public/sw.js`
- Create: `apps/website/src/components/layout/service-worker-register.tsx`
- Modify: `apps/website/src/app/layout.tsx` (mount register component behind env flag `NEXT_PUBLIC_PWA_ENABLED`)
- Modify: `apps/website/src/proxy.ts` (CSP: add `worker-src 'self'` if absent; never loosen `script-src` self/nonce rules)
- Modify: `docs/web.md` §8 (security: SW scope + API exclusion), `docs/operations.md` (flag + rollback)
- Test: `apps/website/e2e/pwa-offline.spec.ts`

**Interfaces:**
- SW precaches: app shell assets + `/saved` + `/emergency` documents only. Runtime rules (locked): navigations → NetworkFirst with shell fallback; **all `/facilities/api/*` and any URL containing `/v1/` → passthrough (never cached)**; static assets → CacheFirst with versioned cache name `pf-shell-v1`.
- Rollback: set `NEXT_PUBLIC_PWA_ENABLED=false` (registration removed) **and** ship a kill-switch `sw.js` that unregisters + clears caches. Document both.

- [ ] **Step 1: Read Next 16 docs** on manifest/metadata + client registration in `node_modules/next/dist/docs/`; inspect current CSP in `proxy.ts` end-to-end (nonce generation via `connection()` — do not disturb).
- [ ] **Step 2: Write failing Playwright test:** with flag on, load `/saved`, go offline (`context.setOffline(true)`), reload `/saved` → renders (empty state or refs list from localStorage); assert a facility API request made offline **fails** (not served stale) — i.e. no API cache.
- [ ] **Step 3: Run; expect FAIL.**
- [ ] **Step 4: Implement** manifest (name, theme-color matching existing brand token, icons: reuse existing favicon assets only — do not commission new artwork in this task), `sw.js`, register component (registers only when flag is `"true"`; unregisters otherwise).
- [ ] **Step 5: CSP change + docs; run offline test twice (flakiness check) + full e2e + responsive.**
- [ ] **Step 6: Commit** `feat(web): add offline shell for saved and emergency pages behind flag`. If Step 2/5 cannot pass without weakening CSP or caching API data: **descope** — delete SW files, keep manifest only, record why in PR. Do not force it.

## Phase 6 — Docs, evidence, rollout

### Task 12: Documentation sweep + evidence + verification matrix

**Files:**
- Modify: `docs/web.md` (routes table: `/saved`, `/compare`, `/emergency`, `/emergency/[slug]`; near-me; PWA limits; design-system note: no new tokens)
- Modify: `docs/api.md` (nearby `distance_m`; capability param if Task 7 shipped; contract-workflow unchanged)
- Modify: `docs/data-dictionary.md` (distance semantics; capability 4-state rule + “not recorded ≠ not available”)
- Modify: `docs/decisions/README.md` (if ADR 0017 index row not already added in Task 1)
- Create: `docs/operations/evidence/2026-12-16-pasilidad-integration/README.md` (dated evidence: screenshots from responsive capture, test outputs summary, reviewer names for emergency content + translations, rollout flag states)
- Modify: `docs/README.md` only if a route/document was added that the index must list (check the document map table)

- [ ] **Step 1: Doc sweep** per file list above; run `uv run python scripts/check_markdown_links.py`.
- [ ] **Step 2: Capture responsive evidence:** `pnpm --filter @philfacilities/website capture:responsive && pnpm --filter @philfacilities/website check:responsive` (expect pass at 390/768/1024/1440/1920 for new pages — add new routes to the capture script’s route list if it enumerates routes explicitly).
- [ ] **Step 3: Full verification matrix (record output in evidence README):**
  ```bash
  just check
  uv run pytest --require-integration
  pnpm --filter @philfacilities/website lint
  pnpm --filter @philfacilities/website typecheck
  pnpm --filter @philfacilities/website build
  pnpm --filter @philfacilities/website test:e2e
  ```
- [ ] **Step 4: Rollout in order, one PR per phase:** Phase 1 → Task 6 → Task 7 (only if gate passed) → Task 8 nav link (only with evidence committed) → Task 9 flag → Task 10 → Task 11 flag on. Each PR description states its gate evidence.
- [ ] **Step 5: Commit** `docs(web): document consumer layer routes, flags, and evidence`.

---

## Self-review checklist (run before first commit of implementation)

1. **Spec coverage:** Spec §5 phases map to Tasks 1 (Phase 0), 2–5 (Phase 1), 6 (Phase 2), 7 (Phase 3), 8 (Phase 4), 9–11 (Phase 5), 12 (Phase 6). Anti-goals are pinned in Global Constraints + Review Focus. Non-goals (ratings/comments/APK/routing engine/new-facility intake) have no tasks — intentional.
2. **Step scan:** Every step is one actionable instruction with a check (test name, command, or file). Where the audit decides values (capability codes, translations, emergency steps), the gate/step says exactly who decides and where it is recorded — not “TBD”.
3. **Type consistency:** `SavedFacilityRef` (Task 4), `HealthService` (Task 2), `NearbyItem.distance_m` (Task 6), `EmergencyTopic` (Task 8), `Locale/UI_STRINGS` (Task 10) are defined once and consumed by later tasks under the same names. `capability` param name is consistent across taxonomy/API/web/emergency CTA.
4. **Review Focus:** each of the 6 items has an owning task test (Tasks 3, 4, 6, 7, 11). Re-check after any descope: if Task 7 descopes, the “Not recorded vs Not available” risk moves to Task 8’s not-recorded note — keep that e2e assertion.
5. **Proportion:** This plan is longer than the spec because the audit gate, contract regeneration, and CSP/PWA constraints are real decisions; no task body contains full implementation code beyond locked signatures/copy.
