# Web component audit — 2026-12-03

Scope: `apps/website/src/` (routes, components, lib). Method: static scan of the
source tree plus the repository's documented conventions in `docs/web.md` and
`docs/design-system.md`. No visual tokens were changed; the reference palette
still lives in `app/globals.css`.

## Findings and actions

| # | Finding | Evidence before | Action |
|---|---|---|---|
| F1 | Two route files did the whole page in one file | `app/facilities/[id]/page.tsx` 800 lines; `app/methodology/page.tsx` 783 lines | Extracted 12 focused facility section components under `components/facility/` and 5 methodology components under `components/methodology/`. Routes are now 101 and 75 lines and only fetch data and compose sections. |
| F2 | `lib/atlas.ts` mixed four responsibilities (shared types, selection/PSGC rules, boundary IO, geometry) in one 601-line module | `wc -l src/lib/atlas.ts` → 601 | Split into `lib/atlas/types.ts` (120), `lib/atlas/selection.ts` (200), `lib/atlas/geo.ts` (294); `lib/atlas.ts` is a 9-line barrel, so `@/lib/atlas` imports are unchanged. |
| F3 | The colour palette was scattered and owned by the wrong layer: `MARKER_COLORS` was defined in `components/atlas/atlas-map.tsx` but imported by `facility-atlas-helpers.ts` and `satellite-render.ts`; the fallback `#1c64f2` was repeated in three modules; ~40 hex/rgba literals lived in renderers | `grep -rn '#[0-9a-fA-F]\|rgba(' src --include=*.tsx --include=*.ts` | Created `lib/atlas-colors.ts` as the single source of truth for SVG, canvas, Three.js and MapLibre colours. All consumers now call `markerColor()`, `SATELLITE_COLORS`, `THREE_COLORS`, `ATLAS_SHADES` or `MAP_UI_COLORS`. Scan after: zero hex/rgba literals outside that module (and `globals.css`). |
| F4 | Ad-hoc Tailwind arbitrary values repeated the same shadow and header colour in nine files (`shadow-[4px_4px_0_0_rgba(...)]`, `bg-[rgba(0,34,110,0.94)]`) | `grep -rn 'shadow-\[' src` | Added named `.shadow-hard`, `.shadow-hard-sm`, `.shadow-hard-lg`, `.shadow-hard-panel`, `.shadow-warning`, `.shadow-danger` utilities in `globals.css`; header uses the `bg-header/94` token. No `shadow-[` remains. |
| F5 | Directory filter options duplicated the API vocabulary. `OWNERSHIP_TYPES` omitted `PRIVATE_INDIVIDUAL_OR_PARTNERSHIP` and `PUBLIC_PRIVATE_JOINT`; `CATEGORY_LABELS` and `PRECISIONS` repeated maps already owned by `lib/format.ts` and `GET /v1/taxonomy` | `src/app/directory/page.tsx` lines 33–93 | Options now come from `getTaxonomy()` through `termOptions()`; offline fallbacks live once in `lib/taxonomy.ts`; precision and inclusion options derive from `PRECISION_LABELS` and `INCLUSION_CLASS_LABELS`. |
| F6 | Methodology page held inline copy arrays (layer flow, connector cards, preservation/geography/delivery cards) although `lib/methodology.ts` already owns the page copy | `src/app/methodology/page.tsx` lines 63–83, 314–328, 366–378, 542–554, 576–590 | Moved the copy to `lib/methodology.ts`; components only render it. |

## Accepted exceptions

- `app/mcp/page.tsx` tool/configuration tables and `app/data/dictionary/page.tsx` field tables are documentation, not a functional vocabulary. MCP paths are kept aligned with the adapter by a contract test (`apps/api/tests/contract/test_api_contract.py`).
- Tile URLs and CSP origins in `lib/map-style.ts` and `proxy.ts` are configuration, not duplication; both are already centralised and env-driven.
- Colour token values remain in `app/globals.css`; `lib/atlas-colors.ts` only mirrors the subset that SVG/canvas/Three.js cannot read as CSS classes, and says so in its header comment.

## Verification

- `pnpm lint` — clean.
- `pnpm typecheck` — clean.
- `pnpm build` — compiled successfully, all 16 routes generated.
- `grep -rn '#[0-9a-fA-F]\|rgba(' apps/website/src --include=*.tsx --include=*.ts` — no matches outside `lib/atlas-colors.ts` (only `&#123;` HTML entities in the dictionary page).
- `grep -rn 'shadow-\[' apps/website/src` — no matches.
- E2E: a full-suite attempt against the local API/DB was attempted but the
  runner was terminated by repeated environment restarts. The three tests that
  completed before termination were unrelated API-reference navigation tests
  that timed out against the large local dataset. E2E is therefore **not**
  claimed as passing for this change; the structural checks above and the
  successful production build are the completed evidence. Re-run
  `pnpm --filter @philfacilities/website test:e2e` in a stable session before
  merging.
