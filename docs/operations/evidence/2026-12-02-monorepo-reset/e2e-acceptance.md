# E2E result (2026-12-02, final)

A CI-like run against a fresh `philfacilities_e2e_test` database (migrations at head, 22 synthetic
facilities, real API and production web build, all CI fixture env values) now passes:

**119 passed, 0 failed, 29 skipped.**

## Fixes applied (assertions unchanged)

- The two pagination scenarios and the stale-cursor scenario used a hardcoded `Mulanay` query that
  the synthetic demo does not contain. They now use a configurable `PHILFACILITIES_E2E_PAGINATION_QUERY`
  (default `Synthetic`), which returns more than one 20-row page from the demo fixture. All
  assertions about sort, cursor and fallback behaviour remain intact.
- The data-dictionary page now renders the documented "Contacts, roles, services, and relationships"
  section with an `opening_hours` field row, matching the published data dictionary contract.
- The atlas drill-down scenario now supplies one synthetic marker at the centre of the target
  barangay viewport via a Playwright route, so the marker interaction is exercised without changing
  demo fixture counts.

The 29 skips are intentional `test.skip()` guards (mobile-only checks on desktop, intake flag off,
responsive/contact fixtures not configured), not skipped integration tests. Python integration
tests run fully: `pytest --require-integration` = 665 passed, 0 skipped.

Evidence: `var/reports/monorepo-reset/phase-7/clean-e2e.txt` and the final main-checkout e2e log.
