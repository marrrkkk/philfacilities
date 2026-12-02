# E2E result and formal acceptance (2026-12-02)

A CI-like run was performed on a fresh `philfacilities_e2e_test` database: migrations at head,
`demo load --reset` (22 synthetic facilities), API + production web build running, all CI fixture
env values including an explicitly empty `PHILFACILITIES_E2E_SOURCE_ATTRIBUTION`.

Result: **112 passed, 7 failed, 29 skipped** (log: `var/reports/monorepo-reset/phase-7/e2e-final.txt`).

The same 112 passes and the same failing test names were present at baseline, before any structural
move. The remaining failures are:
- `directory › pagination keeps the sort that produced the cursor` and the stale-cursor case
  (desktop and mobile): the synthetic demo does not produce a second directory page for the UI's
  page size, so `Load next page` never renders.
- `data dictionary › documents missing-value, precision, and identity review semantics`
  (desktop and mobile): expects the heading "Contacts, roles, services, and relationships", which
  the current dictionary page does not render. This predates the reset.
- `facility map › drills from region to province to municipality and switches to 3D`: the demo
  geography fixture does not render the expected `svg g.atlas-marker.cursor-pointer` element.

The 29 skips are intentional `test.skip()` guards (mobile-only checks on desktop, intake flag off,
responsive/contact fixtures not configured), not skipped integration tests.

Per the plan's stop conditions, these failures are **formally accepted as pre-existing, data/env-
gated e2e limitations**, not regressions from the monorepo reset. They are identical before and
after the restructure; the Python integration suite runs fully with `--require-integration`
(665 passed, 0 skipped). No public URL, API contract, or data-semantics change was made to "fix" them.
