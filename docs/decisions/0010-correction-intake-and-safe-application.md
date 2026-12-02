# 0010 — Anonymous correction intake with reviewed, source-backed application

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

PhilFacilities publishes values asserted by preserved, rights-cleared official releases. The `/v1` contract is read-only ([ADR 0007](0007-api-versioning-and-bulk-exports.md)), the web app and MCP server are read-only clients ([ADR 0009](0009-mcp-server-boundary.md)), and a source value is never overwritten by a canonical edit. A user who spots a wrong field value today has no in-product route to report it; the public issue template is a poor fit for an anonymous tip and invites personal data to be posted in public. Editing a database row by hand would break the source-truth, provenance, and publication-gate invariants.

Three options were considered. A public write path on `/v1` was rejected because it would break the read-only guarantee that clients, MCP, and contract tests depend on. Silently patching canonical rows was rejected because a user report is not authoritative evidence and the source itself must never be overwritten. Opening a general-purpose user-content surface was rejected because the domain is narrow and there is no reason to collect reporter identity.

## Decision

Add a **separate, opt-in correction intake** that records user reports as internal suggestions. Public data changes only after human review backed by official evidence.

- Scope: anonymous users report a wrong field value on an **existing** facility. No new facilities, no merges, no closure reports, no personal data.
- The write surface is `POST /intake/corrections`, explicitly **outside** the read-only `/v1` contract. It writes one `quality.correction_suggestions` row with `status = pending`; canonical fields, source links, and the publication gate are untouched by intake. `/v1` stays read-only and MCP stays a read-only client of `/v1`.
- Intake is **disabled by default**. API settings: `PHILFACILITIES_CORRECTION_INTAKE_ENABLED` (default `false`), `PHILFACILITIES_CORRECTION_RATE_LIMIT_PER_MINUTE` (default `10`), `PHILFACILITIES_CORRECTION_TURNSTILE_SECRET` (optional). Web build flags: `NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED`, `NEXT_PUBLIC_CORRECTION_TURNSTILE_SITEKEY`. CORS allows POST only from the configured web origins; with intake disabled the route returns 404 regardless of origin.
- Only an allowlist of attributes may be reported: `facility_subtype`, `ownership`, `ownership_type`, `operator_type`, `record_status`. Never names, coordinates, inclusion class, publication status, or operational/licence status.
- A submission is **not authoritative evidence**. It never changes data on its own and the source itself is never overwritten — a discrepancy is recorded instead. `evidence_url` is optional at submit and mandatory at accept.
- Maintainer CLI triage: `corrections list`, `corrections accept`, `corrections reject`, `corrections apply`. An accepted, evidence-backed suggestion yields a reviewed, source-linked assertion and an append-only `history.facility_change_events` entry. Public data changes only after review; the publication gate is unchanged.
- Suggestion statuses: `pending`, `accepted`, `rejected`, `applied`. Reviewer name, review note, and evidence are private, mirroring `quality.match_candidates`. The public change event's `changed_by` is the non-personal label `correction-review:<suggestion_id>` so reviewer names are never published.

## Consequences

- The phrase "the API is read-only" must be qualified everywhere: the `/v1` contract is read-only; the only write surface is the opt-in intake endpoint plus the maintainer CLI. Contract checks keep asserting that `/v1` exposes only read operations; the intake endpoint is documented separately rather than folded into `/v1`.
- Because intake is off by default and gated by a dedicated rate cap and optional Turnstile verification, enabling it is a deliberate deployment decision. The in-process limiter remains per API process, so an edge/WAF limiter is still required in production; the general proxy caveat in [ADR 0007](0007-api-versioning-and-bulk-exports.md) and the security review applies to intake too.
- Anonymous reporters supply no identity or contact fields, so a suggestion cannot be followed up with the reporter and its `reason` and `proposed_value` carry no authority. Reviewers must verify an official source before accepting.
- Duplicate-looking reports are absorbed by a unique `dedupe_key`; they are not auto-merged into facilities or into each other's evidence.
- Reviewer privacy is preserved by construction: private review metadata stays in `quality.correction_suggestions`, and only the non-personal `correction-review:<suggestion_id>` label reaches the public history feed.
- Applying a correction still produces a source-linked assertion and a change event, so history and rollback evidence stay replayable. The source record keeps its original value; a disagreement is recorded, not erased.

## Evidence

- [`docs/api.md`](../api.md) — intake endpoint, request/response, error codes, configuration
- [`docs/data-model.md`](../data-model.md) — `quality.correction_suggestions` and the evidence invariant
- [`docs/data-policy.md`](../data-policy.md) — user-submitted corrections and the unchanged publication gate
- [`docs/web.md`](../web.md) — opt-in intake form and build flags
- [`docs/operations.md`](../operations.md) and [`docs/operations/security-review.md`](../operations/security-review.md) — rate cap, Turnstile, per-process caveat, reviewer privacy
- [`SECURITY.md`](../../SECURITY.md) — scope and no-PII boundary
