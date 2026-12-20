# Methodology

> **Purpose**: Explain how PhilFacilities gathers, checks, links and publishes facility data, and how a reader can trace a published value back to its source.
> **Audience**: Contributors, reviewers, researchers and anyone checking what a record does and does not mean.
> **Authoritative sources**: [Ingestion](ingestion.md), [Sources](sources.md), [Data policy](data-policy.md), [Data model](data-model.md), [Adding a source](adding-a-source.md), [Data dictionary](data-dictionary.md). Where this guide disagrees with those documents or the code, they win.
> **Public page**: `/facilities/methodology`, built from `apps/website/src/app/methodology/page.tsx` and `apps/website/src/lib/methodology.ts`.

## 1. The shape of the method

```text
discover → acquire → preserve → parse → validate → normalize
        → resolve → publication gate → report
```

There are nine stages. Each has one check to make, and none of them grants publication permission on its own. The website, map, downloads and MCP server read the API; they do not write to the database behind it. Correction reports are a **separate, opt-in reviewed queue**, not an edit path: the website links reporters to a GitHub issue template, and API clients may use the opt-in intake endpoint; either way a report of a wrong field value changes nothing public until a maintainer reviews it. A maintainer applies it only with official evidence, through a source-linked assertion and change event under the same publication gate. The nine stages above are unchanged. See [Public API](api.md) §12 and [ADR 0010](decisions/0010-correction-intake-and-safe-application.md).

| # | Stage | What goes in, what comes out | What stops it going wrong |
|---|---|---|---|
| 1 | Discover | A custodian and candidate URLs → register entry with an evidence grade | A link to a source is not the same as having read its data. |
| 2 | Acquire | The verified release URL → a preserved file and a source check | Access barriers are recorded and retried, not bypassed. |
| 3 | Preserve | File bytes → a content-addressed object and a SHA-256 manifest | Stored bytes do not change; a bad checksum is an error. |
| 4 | Parse | Preserved bytes → rows with source keys and row/page references | An adapter does not fetch or invent values. |
| 5 | Validate | Parsed rows → acceptance or quarantine | A failed release is set aside; the public one stays up. |
| 6 | Normalize | Accepted rows → typed facility candidates | A blank stays blank; an address does not become a point. |
| 7 | Resolve | Candidates → links to a canonical facility, or review candidates | Similar names are not merged; merges can be undone. |
| 8 | Gate | Claims → published fields or retained private evidence | A public rights state and an approved gate are both needed. |
| 9 | Report | Run outcome → a report, a monitoring row, a replayable release | Nothing is written without an audit trail. |

## 2. Finding sources

Sources are catalogued in [`docs/sources.md`](sources.md) and in the JSON files under `data/sources/`. A source may be the facility of record, an official directory, a project or inventory, a GIS layer, an enrichment source, or just a custodian we have not checked yet. The register records:

- the exact URLs and the custodian;
- evidence labels (`FILE/DOCUMENT VERIFIED`, `DIRECTORY CONTENT VERIFIED`, `OFFICIAL PORTAL VERIFIED`, `FOI ACCESS CONFIRMED`, `FOI LIMITATION CONFIRMED`, `CATALOGUE CANDIDATE`, `DISCOVERY ONLY`);
- the ladder `DISCOVERED → ENDPOINT_TESTED → RECORDS_OBSERVED → ACQUIRED → SCHEMA_VERIFIED → QUALITY_REVIEWED → RIGHTS_REVIEWED → PUBLISHABLE → PUBLISHED`;
- separate blockers: `ACCESS_BLOCKED`, `HUMAN_DOWNLOAD_REQUIRED`, `FOI_REQUIRED`, `AGREEMENT_REQUIRED`, `RIGHTS_UNKNOWN`, `PARTIAL_COVERAGE`, `STALE_SOURCE`;
- coverage, reference period, ownership and operator semantics, and the rights finding.

A candidate is not a dataset. Registration in `sources/registry_data.py` does not publish anything. Check the register with `uv run philfacilities-ingest source-inventory --check`.

## 3. Getting the file

The acquisition catalogue lives in `sources/catalog.py`. Connector shapes cover a single file, a PDF index, server-rendered paging, OSM Parquet/PBF and Geofabrik extracts, and geography and population feeds. A connector owns URLs, bounded HTTP, conditional headers, retries with backoff and response checks. Every attempt appends to `source.source_checks` with HTTP metadata, checksum, timing and the next check date.

Sources needing a login, agreement, FOI response, CAPTCHA or human step are registered as `skipped` with a reason from `skip_reasons.py`, a detail, the official alternate route and a scheduled retry. Reasons group into access blocks (`HTTP_403`, `HTTP_404`, `HTTP_429`, `HTTP_5XX`, `WAF_CHALLENGE`, `TLS_FAILURE`, `DNS_FAILURE`, `TRANSFER_FAILED`), human steps (`LOGIN_REQUIRED`, `AGREEMENT_REQUIRED`, `FOI_REQUIRED`, `CAPTCHA_REQUIRED`, `HUMAN_ACCESS_REQUIRED`) and policy limits (`EXPLICIT_RESTRICTION`, `PRIVACY_RESTRICTION`, `NO_PUBLIC_RELEASE`, `UNVERIFIED_PUBLISHER`). There is no manual queue and no bypass.

## 4. Keeping the original file

The raw store writes `var/raw/<agency>/<dataset>/<release>/<sha256-prefix>-<filename>` with a manifest, or the equivalent object in S3-compatible storage. Writes go to a temporary file, are synced and then renamed. Reads check the manifest; a mismatch raises `RawStoreIntegrityError`. A release is unique on `(dataset_id, sha256)`.

Original column names and values stay in `source.records.raw_payload`. Raw objects are private. We publish derived fields and metadata, and re-host a source file only where its terms allow it. `source replay` checks the stored bytes against the recorded checksum and runs them through current parsers without downloading again.

## 5. Reading and checking

An adapter implements `parse → validate → normalize` over the stored bytes. It checks headings inside `parse()` with `require_columns()` and raises on a missing or renamed column. Rows keep a stable source key and a row or page reference.

Shared helpers in `validators.py` cover:

- file and schema shape, including renamed columns;
- required source IDs and names;
- duplicate keys within a release;
- PSGC decimal shape, leading zeros and hierarchy;
- coordinate ranges and a Philippine plausibility box;
- null-versus-zero semantics and domain constraints.

The acceptance floor defaults to `minimum_acceptance_rate = 0.90` and `minimum_acceptance_rows = 20`; an empty parse fails outright. A failed or below-floor release is quarantined before any canonical write. An implausible coordinate is kept with a quality issue, not deleted or adjusted. A row with an address but no coordinate is stored with null geometry.

Normalization produces typed candidates with inclusion class, ownership, access, functions, roles, contacts and a location with precision and method. Enrichment-only releases fill missing fields on an existing facility. Link-only releases attach evidence without creating records. A blank stays blank.

## 6. Matching and fusion

One canonical facility stands for one real site; each source row remains as evidence. The evidence order is:

1. an exact stable ID from the same source system;
2. an explicit crosswalk or shared identifier;
3. an exact normalized name, the same PSGC unit and a compatible type, with address evidence;
4. agreement of name, place and coordinates, which only produces a candidate;
5. conflicting IDs or distant coordinates, which stay unmerged.

Name folding (case, punctuation, connector words, legal forms, school-type abbreviations) is only for comparison. `aggregation.py` merges a group when every pair qualifies and a strong link joins them: a shared official ID, the same barangay, a shared address token, or points within 250 m. Cross-type pairs wait for a person. `pending` candidates are deterministic, not an approval queue; `match-candidates-resolve` checks them against current evidence. A retired duplicate becomes an internal `merged` tombstone with moved evidence and change events; its old slug still resolves and the merge can be undone.

`fusion.py` stores one derived value per facility and attribute, plus every competing claim. Only the latest published, cleared release from each dataset takes part; blank claims are skipped. Ranking is authority first, then independent support, then recency. `agreed` needs the same value from two distinct agencies; one publisher gives `single_source`; disagreements give `conflict` with the alternatives kept. `--apply` writes only the allowlist (`facility_subtype`, `ownership`, `ownership_type`, `operator_type`, `record_status`). Names are not overwritten.

**Verification.** Provenance is checked by census, accuracy by probability sample, and coverage by a candidate census — three separate claims, reported separately. The provenance census (`audit provenance`, invariants P1–P10) must return zero violations before publication. Accuracy uses a stratified probability sample (`facility_type × island group`, proportional with a per-stratum minimum, PPS within strata) with recorded seed, frame hash, and design weights; two reviewers label each pilot record independently, a third adjudicates, and per-field agreement (Cohen's kappa / Krippendorff's alpha, target α ≥ 0.80) is reported with weighted estimates and 95% confidence intervals. Subgroups with fewer than 30 observations are flagged insufficient, not reported as precise. An LLM may propose labels or extract candidate unit lists for human verification, but it is never ground truth: scale use requires calibration against the human gold set (ECE ≤ 0.10, sensitivity and specificity ≥ 0.90 per field, abstentions reported), otherwise it is triage-only. See [Testing](testing.md) for the commands and gates.

## 7. Rights, privacy and the gate

The checklist in [Data policy](data-policy.md) asks for: the exact release, seen rather than assumed; open public availability; no explicit prohibition; a field-level privacy review; recorded provenance, attribution and a takedown route; and a public rights state together with an approved or published gate. Public states are `publicly_available_verified`, `approved_public_redistribution` and `approved_with_attribution`. `unknown`, `review_required`, `restricted_non_redistributable`, `denied` and `expired` do not publish. A missing licence is neither a ban nor a grant. Agreements, FOI conditions, privacy law and security concerns still control.

Personal names and contacts, student, patient and beneficiary data, staff names and security details are left out. Ownership, operation and access are recorded separately. A regulator is not assumed to be the owner, and a listing is not a claim that a place is open today. The code is Apache-2.0; data rights vary by source. The same gate covers the API, downloads, statistics, map, search and MCP.

## 8. Geography and time

PSGC codes are strings with leading zeros, and administrative units belong to a versioned release with crosswalks between releases. OSM administrative polygons are reference geometry from a saved Geofabrik PBF, not official PSA boundaries; an unresolved code stays blank. Point-in-polygon containment may fill a missing code, and says so. Precision values are `gps_verified`, `field_verified`, `source_gps`, `map_geocoded`, `barangay_centroid` and `unknown`, each with a method. Population observations live in `stats.population_observations`, apart from facilities.

Five dates mean different things: `source_published_at`, the reference period, `retrieved_at`, `processed_at` and canonical `updated_at`.

## 9. Delivery

OpenAPI is the API contract; the generated TypeScript client and drift tests keep the web app read-only. Cursor pagination, typed errors, bounded spatial queries, ETags and rate limits are defined once. The hosted read model is a public-only projection from `scripts/build_public_projection.py`; assertions, raw payloads, internal rows and history stay in the authoritative database. Reports and monitoring are measured from the same published rows, with caveats attached.

## 10. Reruns and failures

| Situation | Result |
|---|---|
| Same checksum, same parser | `skipped_duplicate`; nothing new is written |
| Same checksum, new parser | The stored file is reprocessed and derived rows updated |
| Changed file | A new immutable release; the old one stays |
| Empty, below floor or invalid parse | Quarantined; the public release keeps serving |
| Unexpected apply error | Failed; internal evidence may be quarantined, public data unchanged |
| Second worker | An advisory lock stops the second writer |
| Killed run | A retry picks up the same release |
| `source replay` | Bytes checked against SHA-256 and run through current parsers |

## 11. Code map

| Technique | Implementation | What it is for |
|---|---|---|
| Content-addressed raw storage | `storage.py`, `var/raw/` | Stored bytes keep their checksum; reads detect changes |
| Source-check ledger | `acquisition.py`, `source.source_checks` | A dated record of reachability checks |
| Conditional HTTP and backoff | `acquisition.py` | Bounded probes that respect access controls |
| Single acquisition catalogue | `sources/catalog.py` | One place to register a source |
| Adapter contract | `contracts.py`, `sources/<source>.py` | parse, validate, normalize, with versions |
| Schema-drift detection | `require_columns()`, `validators.py` | A renamed column stops the release |
| Acceptance floor | `registry_data.py`, `pipeline/` | Weak or empty releases do not publish |
| Quarantine and last-good serving | `pipeline/release.py` | A bad release cannot displace the public one |
| Per-dataset advisory lock | `pipeline/locking.py` | One writer at a time |
| Staging before canonical | `pipeline/staging.py` | Row and page references survive |
| Immutable raw payload | `source.records.raw_payload` | Original values stay, including rejected rows |
| PSGC shape validation | `lgu_inventory.py`, `psgc_fill.py` | Leading zeros and hierarchy survive |
| Coordinate plausibility | `coordinate_in_philippines()` | An odd point is kept with a warning |
| Deterministic identity keys | `identity.py`, `matching.py` | Stable IDs and crosswalks come first |
| Evidence-backed clustering | `aggregation.py` | Merges need a strong link |
| Reversible merge tombstones | `release_rollback.py`, `history/` | Evidence moves and the merge can be undone |
| Authority-first fusion | `fusion.py` | Latest cleared claims decide; conflicts stay |
| Rights and publication gate | `rights.py`, `quality.publication_gates` | One gate for every public surface |
| Field-level minimization | adapters, `registry_data.py` | Personal fields are left out |
| PostGIS point-in-polygon | `osm_boundaries.py`, `psgc_spatial_fill.py` | A missing PSGC code can be filled from reference geometry |
| Precision-labelled locations | `core.facility_locations` | Each point says how it was found |
| Temporal separation | `source.releases`, `core` | Publication, reference, retrieval, processing and update dates stay distinct |
| OpenAPI as contract | `apps/api`, `packages/api-client` | Generated client and drift tests |
| Reproducible replay | `replay.py` | Derived rows can be rebuilt from the stored file |
| Public-only projection | `scripts/build_public_projection.py` | The hosted copy has no internal evidence |
| Nonce-based CSP | `src/proxy.ts` | A fresh nonce and a short origin allowlist |
| Labelled synthetic data | fixtures, tests | `is_synthetic=true` marks test records |

## 12. Limits

We do not have a list of every facility in the country. Our counts cover releases we could verify and clear. A listing, a licence or an accreditation does not tell you whether a place is open today. Mapped points from OSM or a barangay centroid are rough locations, not surveyed buildings. Two agencies using the same name is not enough to call them the same site. A public page or API response is not a licence to republish. A field in a source is that source's claim, and we report it as such.

If a publisher or someone authorized to speak for them says a field should come down, we block it from the API first, remove or restrict the affected pages, record the decision and publish a correction or notice where needed. We change the smallest slice that fixes the problem.

## 13. Check a record

1. Search the directory or map and copy the source ID from the facility's evidence panel.
2. Follow the link to `/data/[dataset]` for the agency, release, reference period and attribution.
3. Compare the release date and checksum in the release history with the artifact in the run report.
4. Read the precision and method next to the map point.
5. Check the same evidence through `GET /v1/facilities/{id}/sources` and `GET /v1/facilities/{id}/history`.

## 14. Changing the public explanation

Edit `apps/website/src/lib/methodology.ts` for the copy, `apps/website/src/components/methodology/methodology-nav.tsx` for the in-page links, `apps/website/src/app/methodology/page.tsx` for layout and figures, and this guide for the authoritative detail. Update `apps/website/e2e/app.spec.ts` when the navigation or table behaviour changes. Run `pnpm lint`, `pnpm typecheck`, `pnpm build`, the link check and the relevant E2E tests in the same change.
