# Pasilidad-inspired consumer layer — integration evidence (2026-12-16)

Spec: `docs/superpowers/specs/2026-12-16-pasilidad-integration-design.md`
Plan: `docs/superpowers/plans/2026-12-16-pasilidad-integration.md`
Branch: `feat/pasilidad-consumer-layer`

## What shipped (commit order)

1. `docs(decisions)` — capability audit + ADR 0017 (NHFR 2026-09: `facility_type_detail` 100% filled/45 values; `Service Capability` 10.44% rejected; licensure rejected). Approved codes: `animal_bite_center`, `blood_service`, `dialysis_center`, `birthing_home`, derived only from exact `facility_type_detail` values.
2. `feat(web)` find-by-service chips (existing subtype filters + audited animal-bite capability chip).
3. `feat(web)` before-you-go panel (accreditation phones via `tel:`, source-labelled beds, OSM directions only at known precision, call-ahead copy).
4. `feat(web)` saved facilities (`/saved`, identifier refs only, re-fetched).
5. `feat(web)` compare (`/compare?ids=`, max 3, unknown ids explicit).
6. `feat(api)` nearby `distance_m` (`NearbyItem`, haversine-checked integration test) + `feat(web)` near-me directory mode (GPS denied = no-op).
7. `feat(api)` capability filter (list/within/map/nearby/health endpoints, `/v1/taxonomy health_capabilities`, field-coverage 1.7, search intent chips) + `feat(web)` capability panel (available/not_recorded only — no source encodes absence).
8. `feat(web)` emergency pages (3 WHO-sourced topics; see `../2026-12-16-emergency-content/`).
9. `feat(web)` correction-intake surfacing (directory pointer; production flags documented as deployment vars).
10. `feat(web)` EN/FIL/CEB chrome toggle (navigation/buttons/headings only; data untouched).
11. `feat(web)` offline shell behind `NEXT_PUBLIC_PWA_ENABLED` (precaches `/saved` + `/emergency` only; API traffic never cached; rollback = flag off).

## Verification (this environment, 2026-12-16)

- Python: `uv run pytest -q` → **592 passed, 335 skipped** (DB-backed tests skip cleanly: no Docker/PostGIS on this machine).
- New unit tests: ingestion capability audit (2), schema nearby (2), search query + capabilities (20 total in their files), website node tests (28 across `apps/website/unit/`).
- Website: `typecheck` clean; `eslint src e2e` clean; `next build` clean (all new routes incl. `/manifest.webmanifest`).
- Markdown links: 649 local links resolve (pruned-walk equivalent of `scripts/check_markdown_links.py`; the stock script cannot traverse this machine's broken `.venv/lib64` symlink).
- Full-repo `pnpm lint` fails only on gitignored nested vinext build output under `apps/website/apps/website/.cloudflare/**` (10 errors, none in source) — pre-existing environmental issue, not this change.

## Not verified here (needs the Docker stack / a reviewer)

- Playwright e2e (all new specs: chips, saved, compare-unknown, near-me granted/denied, locale, emergency, PWA-offline, health-profile panel). Docker daemon was unavailable, so the API+DB stack could not start. Run `just check` + `pnpm --filter @philfacilities/website test:e2e` in CI.
- Integration tests `test_nearby_returns_straight_line_distance_in_metres` and `test_capability_filter_rejects_unknown_codes_and_accepts_audited_ones` (need PostGIS test DB).
- Responsive overflow check: **passed** locally against the production build (`pnpm check:responsive`, 48/48 at 390–1440px including `/saved`, `/compare`, `/emergency`, `/emergency/snakebite`). Screenshot captures for the new routes were added to `scripts/capture-responsive.mjs` but not generated here (capturing with the API down would overwrite committed screenshots with error-state images).

## Review fix pass (2026-12-16, fresh-context review of 62a041a..3176737)

- Capability filter now applies `public_source_record_condition(HealthProfile.source_record_id)` inside its EXISTS (same gate as the detail endpoint), with a compiled-SQL unit test and a seeded restricted-profile integration test.
- Emergency hotlines reduced to the two verified numbers (911, Red Cross 143); Poison Control/RITM removed as unverifiable; CVD citation added; “reviewed” wording corrected to “sources checked”.
- Service worker navigation caching allowlisted to `/saved` + `/emergency*` (scope-derived precache, no `ignoreSearch` fallback); flag-off now deletes `pf-shell-*` caches as well as unregistering.
- Map forwards `subtype`/`capability` (atlas filter keys + labels); blood/dialysis/birthing chips retargeted to audited capability codes; accreditation dates shown in Before-you-go; capability rows cite the published facility type + source evidence.
- CI: web unit tests run in the `web` job (`test:unit`, 35 tests); e2e job sets `PHILFACILITIES_E2E_HEALTH_SLUG=synthetic-demo-accredited-hospital-01` and `NEXT_PUBLIC_PWA_ENABLED=true` so the health-panel and offline pins execute.
- Medical review of emergency content and re-verification of Poison Control / RITM numbers — see `../2026-12-16-emergency-content/README.md`.
- Native-speaker review of FIL/CEB chrome strings.

## Deployment switches to set (owner action)

| Variable | Where | Purpose |
|---|---|---|
| `NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED=true` + `PHILFACILITIES_CORRECTION_INTAKE_ENABLED=true` (+ Turnstile pair) | GitHub build vars / Heroku config | Intake form actually renders and accepts submissions (already documented in `docs/operations.md` §3) |
| `NEXT_PUBLIC_PWA_ENABLED=true` | GitHub build vars | Registers the offline shell; unset to roll back |

## Deliberately not shipped

- Suggest-a-new-facility intake (separate write surface; needs its own privacy/rights design).
- Ratings/comments/photos, accounts, Android APK, routing/travel-time engine, NHFR `Service Capability` filter, hospital-level filter.
