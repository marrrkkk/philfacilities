# Ingestion

> **Implementation**: `apps/ingestion/philfacilities_ingest/`
> **Authority for source metadata**: `sources/registry_data.py` + `sources/catalog.py`
> **Authority for publication**: [Data policy](data-policy.md)
> **See also**: [Adding a source](adding-a-source.md) · [Data model](data-model.md) · [Sources](sources.md)

Ingestion is a first-class product component. It is reproducible, observable, source-aware, and safe to rerun. A failed download, schema change, or validation failure must never replace the last good public release.

```text
discover → acquire → preserve → parse → validate → normalize
        → resolve → publication gate → report
```

## 1. Design rules

- **Acquisition and parsing are separate.** A connector owns discovery and acquisition; an adapter owns `parse → validate → normalize`. An adapter never downloads and never invents a missing value.
- **The catalogue is data-driven.** A source is declared once in `sources/registry_data.py` and wired once in `sources/catalog.py`. The CLI, runner, checks, and scheduled jobs read that catalogue. Do not add a `load-<source>` command or a source-specific branch to `pipeline/`.
- **Raw source truth is immutable.** Every acquired artifact is preserved with a SHA-256 before parsing. Original column names and values stay in `source.records.raw_payload`.
- **Validation fails closed.** Missing required columns, unreadable files, and shape changes raise; they do not produce a guessed release. An empty parse or a release below its acceptance floor is quarantined before canonical writes.
- **One writer per dataset.** A session-level PostgreSQL advisory lock covers the whole preserve/parse/apply/report lifecycle; a second worker fails fast instead of interleaving canonical writes.
- **Internal evidence cannot rewrite a public profile.** Assertions and child rows from an internal-only release are stored for audit but read-gated; they may not change a public facility's canonical identity, current location, profiles, or publication state.
- **Publication is not an ingestion side effect.** A record becomes public only when the dataset rights state, dataset gate, and release gate all pass.
- **Ambiguity is preserved.** Matching produces review candidates; it never merges on name similarity. Conflicting field claims are retained, not overwritten.

## 2. Module map

| Module | Responsibility |
|---|---|
| `acquisition/acquisition.py` | Bounded sync and async HTTP requests, conditional headers, retries/backoff, per-host async concurrency, streamed hashing, response classification, signature checks, source-check ledger |
| `acquisition/storage.py` | Content-addressed raw store; filesystem and S3-compatible backends |
| `contracts.py` | `ReleaseSpec`, `ParsedRelease`, `FacilityCandidate`, `ValidationResult`, adapter protocol, lazy `CandidateBatch` native capsule |
| `sources/definitions.py` | `SourceDefinition`, `AgencyRef`, `DatasetRef`, `RightsDecision`, `AccessSpec`, `CheckSpec` |
| `sources/registry_data.py` | `REAL_SOURCES`: keys, URLs, access/rights metadata, rights basis, attribution |
| `sources/registry.py` | Publication decisions, source checks, acquisition helpers; re-exports registry data |
| `sources/catalog.py` | `SOURCES` and `CONNECTORS`: the single acquisition catalogue |
| `sources/connectors/` | Reusable acquisition shapes: single file, PhilHealth index, OSM Parquet/PBF, EBEIS paging, geography/population |
| `sources/adapters/<source>.py` | Source-specific parsing, validation, normalization |
| `source_runner.py` | Generic `run_source`, `validate_source`, `run_selection` |
| `pipeline/replay.py` | Manifest-driven replay of preserved raw releases through current parsers |
| `pipeline/release.py` | Source/release lifecycle, duplicate detection, run reports |
| `pipeline/locking.py` | Per-dataset PostgreSQL advisory lock |
| `pipeline/staging.py` | Binary-COPY source-record staging into a session TEMP table, set-based upsert/reconciliation, row-count anomaly checks |
| `pipeline/canonical.py` | Canonical facility writes, source links, locations, assertions, quality issues |
| `pipeline/geography.py` | PSGC releases and administrative units |
| `pipeline/osm_boundaries.py`, `domain/psgc_spatial_fill.py` | OSM boundary preservation; set-based `ST_Subdivide`/`ST_Covers` point-in-polygon PSGC fill/refinement |
| `pipeline/stats.py` | Population observations |
| `pipeline/runner.py` | The single facility-release orchestration path |
| `native.py` | Optional Rust encoders with verified pure-Python fallbacks (COPY frames, JSONB, EWKB, hashes, UUIDv7) |
| `apps/ingestion/rust/philfacilities-native/` | `PyO3`/`maturin` crate: `pg_binary`, `hash_canon`, `uuid7`, and streaming `parsers::geoparquet`, `parsers::xlsx`, `parsers::csv_bukas`, `parsers::html_tables` row streams; used behind the same `HAS_NATIVE` check |
| `domain/validators.py` | Shared coordinate, PSGC-shape, required-field, duplicate-key checks |
| `domain/identity.py`, `domain/matching.py`, `pipeline/aggregation.py` | Name folding, deterministic candidates, whole-registry clustering |
| `domain/fusion.py` | Attribute assertions/fusions and safe allowlisted application |
| `domain/curated.py`, `domain/curated_identity.py`, `commands/curated.py` | Versioned curated corrections and identity decisions: schema validation, exact-ref resolution, deterministic release, assertion/change-event writes, audited merges |
| `pipeline/release_rollback.py` | Pre-release snapshots and conservative rollback |
| `cli.py`, `commands/` | Typer apps, ordered command registration, command bodies by domain |

## 3. The release lifecycle

1. `SourceDefinition.release_spec()` combines reviewed registry metadata with the acquired artifact.
2. The runner takes the dataset's advisory lock, then the raw store writes `var/raw/<agency>/<dataset>/<release>/<sha256-prefix>-<filename>` plus a manifest (or the S3 equivalent). Writes are atomic (temporary file, fsync, rename).
3. The release row is created or reused; `(dataset_id, sha256)` is unique.
4. An unchanged already-published checksum returns `skipped_duplicate`. A new `parser_version` triggers automatic reprocessing; a failed reprocess is retried rather than skipped even without `--reprocess`.
5. The adapter parses, validates, and normalizes. A parse/validation failure, empty parse, or acceptance below the floor marks the release `failed` and quarantines it; the previous published release stays public.
6. Staging writes source records with row/page references.
7. Canonical writes create or link facilities, locations, observations, assertions, and quality issues. Write-side gating prevents an internal-only release from rewriting an already public facility.
8. The publication gate is evaluated from dataset and release rights state, not file reachability.
9. The run report records counts, issues, checksum, parser/schema versions, acceptance/rejection rates, and the gate result.

Re-running a killed command resumes the same release rather than creating a duplicate. Use `--reprocess` only when a parser, schema, or key-scheme change requires rebuilding derived rows from the preserved artifact; a parser-version change does this automatically.

## 4. Commands

```bash
# Catalogue and status
uv run philfacilities-ingest source list
uv run philfacilities-ingest status
uv run philfacilities-ingest monitoring

# Acquire and load
uv run philfacilities-ingest source run philhealth
uv run philfacilities-ingest source run --group approved
uv run philfacilities-ingest source run deped-ebeis --region ncr

# Validate without canonical writes
uv run philfacilities-ingest source validate philhealth --fixture var/raw/.../file.pdf
uv run philfacilities-ingest source run philhealth --dry-run

# Controlled import of a preserved artifact
uv run philfacilities-ingest source run bir --input var/raw/bir/.../rao-006-2025.pdf

# Replay preserved releases through current parsers
uv run philfacilities-ingest source replay docs/operations/replay-manifest.example.json

# Fresh access evidence and rebuild pack
uv run philfacilities-ingest probe-sources
uv run philfacilities-ingest rebuild-report
```

`source run` exits non-zero if any selected source fails. Select by key or `--group approved|skipped`; `--exclude` repeats. `--dry-run` acquires and validates but writes no canonical or staging rows. `--input` is limited to one source key. Source-specific options are generic runner options: `--region` (EBEIS), `--file`/`--provider-category` (PhilHealth), `--dataset` (BetterGov population), `--pbf-path`/`--extract-out` (OSM PBF).

`source replay` never re-downloads: each manifest entry names a stored `release_id` or `raw_object_uri`, bytes are verified against the recorded SHA-256, then passed through the current connector and adapter with `reprocess=True`. See `docs/operations/replay-manifest.example.json`. Manual imports (`ingest-file`) require `--reviewer` when the supplied rights state may publish records; the command never invents a rights decision.

Location helpers fill missing geography without guessing: `fill-locations-from-osm` adds a labelled `map_geocoded` community point only on an exact name + city match with a unique OSM candidate; `fill-location-psgc` resolves a missing PSGC code from linked source payloads (exact code, release correspondence, or admin-name hierarchy, read case-insensitively so ArcGIS-style keys such as `Barangay`/`Municipality` resolve too) and refines a pointed municipality-level code to a descendant barangay; `import-osm-boundaries` preserves OSM polygons; `fill-location-psgc-from-map` uses point-in-polygon containment. Every accepted value is written as a source-linked `AttributeAssertion` and each command is an idempotent dry run until `--apply`.

## 5. Source groups and access

| Group | Meaning |
|---|---|
| `approved` | Automated acquisition with a recorded rights/publication decision |
| `skipped` | No automatic public route; returns `status=skipped` with a reason, detail, official alternate route, and next automatic retry |

A skipped source is still listed, checked where possible, and retried automatically. It is not deleted or placed in a human queue. Controlled reasons live in `domain/skip_reasons.py`: `HTTP_403`, `HTTP_404`, `HTTP_429`, `HTTP_5XX`, `WAF_CHALLENGE`, `LOGIN_REQUIRED`, `AGREEMENT_REQUIRED`, `FOI_REQUIRED`, `CAPTCHA_REQUIRED`, `HUMAN_ACCESS_REQUIRED`, `TLS_FAILURE`, `DNS_FAILURE`, `TRANSFER_FAILED`, `EXPLICIT_RESTRICTION`, `PRIVACY_RESTRICTION`, `NO_PUBLIC_RELEASE`, `UNVERIFIED_PUBLISHER`.

A release that does not parse or validate remains a `failed` run and is quarantined; that is not a skip. The raw artifact stays in the store, the previous published release stays current, and the failure is reported. An unexpected discovery exception is a `failed` run, not a controlled skip, so connector bugs stay actionable.

## 6. Storage layers

> **Hosted read model.** The Heroku database is a derived, public-only
> projection built by `scripts/build_public_projection.py`, never an ingestion
> target. `just publish` copies public facilities, current locations, profiles,
> global lookups and slim source evidence into a scratch database, dumps it with
> a manifest, and a GitHub workflow installs it. Assertions, raw payloads,
> internal rows and change history stay in the authoritative database. See
> [Hosting](operations/hosting-heroku-cloudflare.md#free-tier-quota-constraint-important).

### Raw layer

Exact agency file/response plus URL, retrieval time, HTTP metadata, source publication/reference date, SHA-256, access/terms classification, parser version, and release label:

```text
var/raw/<agency>/<dataset>/<release>/<sha256-prefix>-<filename>
```

With `PHILFACILITIES_S3_BUCKET` configured, the same abstraction stores objects in the bucket. Raw objects are private by default; publish derived fields and metadata rather than re-hosting a source file unless its terms permit. Filesystem writes are atomic and reads verify the manifest; a checksum mismatch raises `RawStoreIntegrityError` and the store is never silently repaired.

### Staging

Source-specific records with original values and row/page references. A source record belongs to exactly one release and at most one canonical facility.

### Canonical

Facilities, locations, functions, services, roles, relationships, domain observations, geography references, assertions/fusions, quality issues, and change events. See [Data model](data-model.md).

## 7. Validation

Shared helpers in `domain/validators.py`: `coordinate_in_philippines` / `coordinate_issue` (plausibility box only). `sources/common.py` owns `require_columns()` (schema drift) and `normalise_code()` (codes kept as strings with leading zeros); PSGC shape checks live in `pipeline/lgu_inventory.py` and `domain/psgc_fill.py`. Each adapter owns its own required-field and duplicate-row checks inside `parse()` and raises on missing/renamed columns. Validation covers file/schema shape, required IDs and names, duplicate rows, PSGC existence/hierarchy, coordinate ranges and precision, null-vs-zero semantics, and domain constraints. An implausible coordinate is retained with a warning and a quality issue; never silently deleted or "corrected".

A source row with an address or PSGC code but no coordinate is stored as the current location with null geometry. No point is invented, and an address-only claim never displaces a coordinate-bearing location.

**Release acceptance floor.** Defaults: `minimum_acceptance_rate = 0.90`, `minimum_acceptance_rows = 20`. The row floor avoids failing a tiny release on one malformed row; above the floor the accepted share must meet the rate floor; an empty parse is always fatal. A failed release is quarantined before any canonical write with a `release_empty` or `acceptance_rate_below_floor` quality issue. Sources may override the floor in `registry_data.py` with a recorded justification.

## 8. Identity resolution

One canonical facility represents one real-world facility; source rows stay attached as evidence and a duplicate is retired as an internal `merged` tombstone, never deleted. Evidence ranking:

1. exact source-specific stable ID within the same source system;
2. explicit official crosswalk or shared identifier;
3. exact normalized name + current PSGC unit + compatible subtype + different agency;
4. independent agreement of name, place, and coordinates → candidate only;
5. conflicting IDs or distant coordinates → unmerged candidate.

Names are folded for comparison only (case, punctuation, connector order, `St.`/`Saint`, legal forms, school-type abbreviations); the fold never rewrites a source value. Subtype labels are compared as families, not raw strings. `pipeline/aggregation.py` groups candidates and merges a cluster only when every pair is auto-eligible and at least one strong bridge exists (shared official ID, same barangay, shared address token, or points within 250 m). Exact name + same city alone is normally not enough; a cross-type pair becomes review-only (`cross_type: true`).

```bash
uv run philfacilities-ingest consolidate-facilities                 # dry run
uv run philfacilities-ingest consolidate-facilities --apply --limit 100
uv run philfacilities-ingest match-candidates-generate
uv run philfacilities-ingest match-candidates --status pending
uv run philfacilities-ingest match-candidates-resolve               # dry run
uv run philfacilities-ingest match-candidates-resolve --apply
uv run philfacilities-ingest match-candidates-accept <id> --reviewer <name> --note "..."
uv run philfacilities-ingest match-candidates-reject <id> --reviewer <name> --note "..."
uv run philfacilities-ingest match-candidates-merge <id> --reviewer <name> --note "..."
uv run philfacilities-ingest match-candidates-undo-merge <id> --reviewer <name> --note "..."
```

For a large backlog, `--commit-every N` and `--defer-fusion` keep completed work and rebuild fusion once. Do not run two write passes at once. Accepting is separate from merging; undo refuses when moved evidence has changed. A merged slug remains an alias to the survivor. Other passes: `normalize-display-names`, `normalize-facility-slugs`, `consolidate-numeric-slugs`, `normalize-health-subtypes`, `refine-health-ownership`, `normalize-school-subtypes` (dry run first, then `--apply`).

`finalize-data` runs these deterministic passes in dependency order: reviewed corrections, reviewed identity decisions, OSM coordinate gap-fill, PSGC fill, OSM location preference (a facility with an OSM point keeps that point current, with the displaced row retained as history), map-derived PSGC correction with prefer-map semantics (the containing OSM boundary unit wins over source-supplied codes; skipped when no boundary layer has been imported via `import-osm-boundaries`), PSA/COD-AB polygon resolution of every pointed location (the containing barangay polygon wins over source-supplied claims such as HOT `adm4_pcode`, refines municipality-, province-, and missing-level codes down to the containing barangay, and resolves points lying in a neighbouring municipality through the atlas `index.json` municipality bboxes; points outside every polygon downgrade an existing barangay claim to the municipality; skipped when no `--polygons-path` is given), match-candidate generation and resolution, exact/evidence-backed merges, slug and display-name normalisation, domain refinements, a final fusion rebuild, the reviewed campus reconcile, and the campus coverage census. Corrections and identity decisions run first so every later pass sees the reviewed survivor and values; the campus reconcile runs last because every merge, name, and location pass has settled by then. The CLI defaults to `data/curated`, `data/curated/campuses`, `var/reports/data-integrity/campus-coverage.json`, and the atlas PSA/COD-AB polygon directory (`apps/website/public/atlas/geo/m`); library callers pass those paths explicitly. A `source run --group approved` invokes the same defaults automatically after ingestion, so deleting the database and re-ingesting the preserved releases reproduces the finished registry rather than only the raw claims. Run `uv run philfacilities-ingest finalize-data` (dry run) or `--apply` to finish an already-ingested database; repeat `--only <pass>` to run a subset on a large registry; include `curated_corrections`, `curated_identity`, `campus_reconcile`, and `campus_coverage` in the selection when using `--only`.

## 9. Field-level fusion

`domain/fusion.py` writes one derived value per facility/attribute plus every competing claim in `core.facility_attribute_fusions`:

- Only claims from the dataset's latest published, rights-cleared release participate.
- Empty/missing claims are ignored, not treated as zero or false.
- Ranking is authority-first (`curated` > `official` > `unknown` > `community` > `synthetic`, then coverage scope), then independent support, then recency. Raw frequency does not outrank an official source.
- `agreed` requires the same normalized value from at least two distinct agencies; one publisher's records stay `single_source`.
- Disagreements become `conflict` with the preferred claim as derived value and all alternatives retained.
- `--apply` writes only the safe allowlist: `facility_subtype`, `ownership`, `ownership_type`, `operator_type`, `record_status`. Equal-authority conflicts stay derived-only; a single-source value only fills a missing field. Fusion never overwrites names; a reviewed correction is the only path that changes `display_name`.
- Recomputation removes stale rows; merges and rollbacks invalidate affected rows. Fusion is fully automatic; there is no review queue.

```bash
uv run philfacilities-ingest fuse-attributes
uv run philfacilities-ingest fuse-attributes --all --apply
uv run philfacilities-ingest fusion-report --status conflict
uv run philfacilities-ingest fusion-report --json
```

### Curated corrections

A reviewed correction is a versioned input under `data/curated/`, never a manual database edit. The correction names its target by exact `(agency_code, source_entity_id)`; the stored `source_entity_id` is compared verbatim, including any prefix it carries. An exact ref that resolves to no facility fails `CURATED_REF_NOT_FOUND`; one that resolves to more than one facility fails `CURATED_REF_AMBIGUOUS` and needs an identity decision first.

```bash
uv run philfacilities-ingest curated validate --path data/curated
uv run philfacilities-ingest curated apply --path data/curated --only corrections          # dry run
uv run philfacilities-ingest curated apply --path data/curated --only corrections --apply
```

Each applied record writes one curated source record in a deterministic `CURATED-<sha256[:12]>` release, one `review_status='confirmed'` assertion, the canonical field update, and one `history.facility_change_events` row with `changed_by='curated:<correction_id>'`. The original source value is never overwritten. A location correction creates a new current location and demotes the old row to history; a name correction keeps the slug and adds the old slug as an alias. Reapplying identical content reuses the release and is a no-op. Two active records for the same target and attribute fail before any write; a changed decision is a new record with `supersedes`, never an in-place edit of an applied file. See [`data/curated/README.md`](../data/curated/README.md) for the record schema and review protocol.

### Curated identity decisions

An identity decision merges two facilities that are the same real-world place. It names one survivor and one or more duplicates by exact `(agency_code, source_entity_id)`, never by name similarity, and it records the evidence and reviewer role in `data/curated/identity/`. Validation resolves every ref before any write: no facility fails `CURATED_REF_NOT_FOUND`, more than one fails `CURATED_REF_AMBIGUOUS`, and a merged tombstone fails `CURATED_REF_NOT_FOUND` with a tombstone reason. Each duplicate becomes an accepted `quality.match_candidates` row with `match_method='curated_identity'` and is then applied through the audited merge path.

A merge remaps `core.facility_relationships`: an edge endpoint on the duplicate moves to the survivor, a duplicate edge collapses to one row with `merged_from` evidence, and a self-loop is removed. A merge that would leave a child with two distinct `PARENT_OF` parents fails `RELATIONSHIP_MULTI_PARENT` before any canonical row moves. Undo restores the original endpoints and recreates deduplicated or collapsed edges; if the audit no longer matches the stored rows, undo fails closed.

```bash
uv run philfacilities-ingest curated validate --path data/curated --only identity
uv run philfacilities-ingest curated apply --path data/curated --only identity          # dry run
uv run philfacilities-ingest curated apply --path data/curated --only identity --apply
```

The decision file is append-only after it has been applied. Reapplying it is a no-op because every duplicate ref now resolves to the survivor. The UPLB pair in `data/curated/identity/2026-12-03-uplb.jsonl` is the first real case: the OSM campus parent merges into the CHED/Wikipedia parent, and both OSM College of Arts and Sciences records merge into the Wikipedia child, leaving one parent with nine children before the reviewed campus manifest adds CPAf and the Graduate School.

### Enrichment-only and link-only releases

An adapter may set `FacilityCandidate.enrichment_only=True` when rows add evidence to an existing facility rather than identify it. The pipeline then matches by stable agency entity ID (or an exact DOH code on a health profile), records source links/assertions/events as usual, fills only null/placeholder canonical and profile fields, never updates `display_name`, and may create a missing typed profile. The DepEd SY 2020-2021 Masterlist and DOH NHFR use this mode.

`link_only=True` is for stale or community-compiled snapshots that must never add registry records: the row links by exact entity ID and is stored as evidence, while an unmatched ID becomes an `unmatched_link_only_row` quality issue. The OSM 2019 MaPaaralan point table uses this mode.

### Campus parent links

A candidate may set `FacilityCandidate.parent` to a `ParentRef` carrying the parent's exact `(agency_code, source_entity_id)`. The pipeline resolves the parent through the same stored source link used by crosswalks; never by name; and writes one `PARENT_OF` edge with the parent as subject and the child as object. The edge is upserted, so replaying a release refreshes its source record and evidence without creating a duplicate. If the parent cannot be resolved, no child facility is created: the source record stays as evidence with an `unresolved_parent_facility` quality issue.

`link_refs` resolve first, so a child article crosswalked to an existing OSM or CHED facility attaches the relationship to that canonical record instead of creating a duplicate. The Wikipedia campus adapter uses `enrichment_only=True` plus `link_only=True` for the parent and `enrichment_only=True` for children, so article-level facts fill gaps without renaming, reclassifying, or duplicating the existing institution. Children created from an article are `facility_unit` records with their own slug and location; they remain in the map and directory alongside the parent.

#### Reviewed campus manifests

A reviewed manifest under `data/curated/campuses/<campus-key>.json` is the only reviewed source of a campus hierarchy. It names the parent and every unit by exact `(agency_code, source_entity_id)` refs, records the official unit list and review date, and may create a genuinely missing unit from an evidence-backed `create` block. The JSON Schema is `data/curated/schema/campus.schema.json`. A manifest never links by name, never reclassifies an existing child, and never invents a coordinate.

```bash
uv run philfacilities-ingest campus validate --path data/curated/campuses
uv run philfacilities-ingest campus ingest --path data/curated/campuses --apply
uv run philfacilities-ingest campus reconcile --path data/curated/campuses --apply
uv run philfacilities-ingest campus coverage --output var/reports/data-integrity/campus-coverage.json
```

`campus ingest` resolves every ref and writes one deterministic `curated-campuses` release, one source record per parent/unit, and the curated source links. `campus reconcile` writes the `PARENT_OF` edges and fills PSGCs after all merges; it is idempotent. Both stages share the same exact-ref resolution. A ref that resolves to no facility fails `CAMPUS_REF_NOT_FOUND`; a ref linked to more than one facility fails `CAMPUS_REF_AMBIGUOUS`; a merged tombstone or internal record fails `CAMPUS_REF_TOMBSTONE`.

Reconcile enforces one `PARENT_OF` parent per child (`CAMPUS_MULTI_PARENT`) and one level of hierarchy. If the parent's current location has no PSGC, a new current row keeps the existing point and adds the manifest PSGC with `method='campus_manifest_psgc'`; a differing parent PSGC fails `CAMPUS_PSGC_CONFLICT` rather than overwriting it. A child with no PSGC inherits the parent code with `method='campus_parent_psgc'`; a child that already has a different PSGC keeps it and records `CAMPUS_CHILD_PSGC_DIFFERS`. A child with no point gets an administrative-only row with no coordinates and a `CAMPUS_LOCATION_UNSUPPORTED` warning. The old current location row is demoted to history, never deleted.

`finalize-data --apply` runs the reconcile and coverage as its last passes, after fusion. `campus coverage` classifies each known candidate as `linked`, `single_unit`, `unresolved`, or `not_a_campus`, with the manifest, official list, counts, and warnings as evidence. The report also publishes the linked share of the top 500 priority candidates, regional and facility-type breakdowns, and the unresolved queue with missing evidence and an owner role.

The census is conservative. A name prefix, shared PSGC plus proximity, OSM `amenity=university|college`, or an existing `PARENT_OF` edge can queue a candidate, but none can write an edge. OSM `amenity=school` is deliberately not a campus signal because the extract tags every school that way. Only a reviewed manifest with exact refs creates or retires an edge.

Phase 4 links UPLB: one parent, eleven children, one College of Arts and Sciences, and a PSGC on every child. Phase 5 adds UST: one parent, fourteen existing units linked by exact ref, and seven official higher-education units still unresolved (Graduate School, Graduate School of Law, College of Nursing, Faculty of Pharmacy, College of Rehabilitation Sciences, Institute of Religion, and College of Science). The UST official list is marked incomplete so the missing units stay in the backlog. Phase 5 also adds 28 more reviewed campus manifests, for 30 linked campuses and 108 `PARENT_OF` edges in total; every linked child carries a PSGC and a point, and every unresolved candidate stays in the coverage census with a class, reason, missing evidence, and owner. The Wikipedia UPLB and UST code seeds are retired and write no parent edges; the manifests are the only source of those relationships.

## 10. Idempotency and failure behaviour

| Situation | Result |
|---|---|
| Same checksum already published, same parser | `skipped_duplicate`; no new release or rows |
| Same checksum, new parser version | Automatic reprocess; versions and derived rows updated |
| Changed file | New immutable release; previous retained |
| Empty parse / below floor / validation failure | Release `failed`/`quarantined`; previous published release stays public |
| Unexpected error during apply | Release `failed`; never-public becomes `quarantined`, previously published keeps serving |
| Failure on a previously published release | Release keeps `published`; run records the failure |
| Second worker for the same dataset | `IngestionLockError`; retry after the first finishes |
| Killed run | Resumes the same release on retry |
| `--reprocess` / `--force-reapply` | Rebuild derived rows; `--force-reapply` re-applies even unchanged payloads for new child tables |
| `source replay` | Verifies SHA-256 and reprocesses the existing release |

`--reprocess` skips unchanged already-linked rows so replay cannot churn canonical names. Use `--force-reapply` when adding a new derived table, then review the affected release; it can let a competing source change an established value.

## 11. Reports and monitoring

Every run records source/dataset/release, discovery URL, retrieval time, checksum, source publication and reference dates, parser/schema versions, input/parsed/accepted/rejected counts, rates, duplicates, null rates, PSGC match rate, coordinate precision distribution, match candidates, validation failures, and the publication result. Reports go to `var/reports/`; `status` summarises counts and recent runs; `compare-releases` is a read-only comparison. The rebuild evidence pack lives under `var/reports/rebuild/`.

Source checks append to `source.source_checks` with `ok`, `not_modified`, `access_blocked`, `not_found`, `schema_changed`, or `request_failed` and a `next_check_at`. `source check --due` exits `2` for actionable failures and can POST to `PHILFACILITIES_ALERT_WEBHOOK_URL`. A successful check does **not** publish data.

```bash
uv run philfacilities-ingest source check philhealth
uv run philfacilities-ingest source check --due
```

Operator procedures: [source monitoring](operations/source-monitoring-runbook.md), [Operations](operations.md).

## 12. Write-path throughput settings

- **Deferred view refresh.** Each release transaction disables LLVM JIT and
  sets `synchronous_commit` from `IngestSettings` (`off` by default; raw
  releases are immutable and SHA-256 verified before any canonical write, so a
  crash leaves the interrupted release to be superseded on retry). Production
  jobs that require strict local commit visibility can set
  `PHILFACILITIES_SYNCHRONOUS_COMMIT=true`.
- **`run_selection` refreshes once.** A batch run passes
  `defer_mv_refresh=True` to every release: `pipeline/runner.py` skips the
  per-release `refresh_coverage_after_publication` hook, and `source_runner.py`
  calls `refresh_all_mvs(session)` once after the last release and any
  `finalize-data` pass. The two views (`stats.api_field_coverage` and
  `stats.search_terms`) refresh concurrently on separate AUTOCOMMIT
  connections. A single-source interactive run keeps the per-release hook by
  default; `ingest source run` can opt out with `defer_mv_refresh`.
- **Manual refresh.** `uv run philfacilities-ingest refresh-views` performs the
  same paired refresh after out-of-band canonical edits. Multi-file benchmark
  suites defer by default and offer `--no-defer-mv-refresh` for the old
  per-file behaviour.
- **Set-based health observations.** Licences and accreditations are staged with
  binary COPY and inserted with `ON CONFLICT DO NOTHING` on their natural keys,
  replacing one existence SELECT and one ORM insert per candidate. Existing
  claims are never rewritten; a NULL `valid_until` still behaves exactly as the
  old equality-based lookup did.
- **Set-based typed profiles.** New school, health, and utility profiles are
  queued as plain mappings and written with binary COPY into one temp table per
  table, then upserted on their natural keys (facility + agency ID). Health
  profiles have no unique constraint, so they use `ON CONFLICT DO NOTHING`.
  Post-create profile mutations are copied into the queued row before flush so
  enrichment and replay semantics are unchanged.
- **Set-based facility inserts.** New canonical facilities are queued as plain
  mappings and written through binary COPY into a temp table, then inserted in
  one statement. Post-create ownership/access refinements mutate the transient
  object and are copied into the queued row before flush, so a set-based insert
  produces the same canonical values as the ORM path. A dedicated
  `BULK_FACILITIES_KEY` keeps direct `_apply_candidate()` callers on the ORM
  path.
- **Set-based location inserts.** New facility locations are queued as plain
  mappings and written through binary COPY into a temp table, then inserted in
  one statement. Points are encoded as PostGIS EWKB natively (no server-side
  WKT parsing). Current-location precedence is still decided in the apply loop
  with its prefetched state; if an earlier row in the same batch is retired
  before the flush, that decision is propagated to the queued row so the
  partial unique current-location index still sees exactly one current row.
- **Set-based source links.** During bulk apply, `facility_source_links` are
  queued as plain mappings and written through binary COPY into a temp table,
  then upserted with one `INSERT ... ON CONFLICT (facility_id, source_record_id)
  DO UPDATE`. The original `match_method` and `match_confidence` are never
  rewritten on replay; only the entity id, status, and evidence are refreshed.
  This replaces one existence SELECT and one ORM insert per candidate.
- **NativeBatch bridge.** Adapters may return a `CandidateBatch` sequence of
  compact rows instead of a fully materialised candidate list. It implements
  `len`/iteration/indexing and lazily builds `FacilityCandidate` dataclasses, so
  `test_adapter_contract.py` and every existing consumer see the same objects.
  `ParsedRelease.native_batch` carries the capsule, and
  the runner registers it in `session.info` for the future binary-COPY apply
  stage without changing `parse`/`validate`/`normalize`. The EBEIS adapter now
  returns a `CandidateBatch` whose compact rows come from the Rust HTML stream,
  so the batch is native-backed end to end.
- **Snapshot idempotency across flushes.** The set-based snapshot stage records
  every facility ID it has snapshotted in a session set, so a later candidate in
  the same release cannot insert a second ORM snapshot and violate the unique
  `(release_id, facility_id)` constraint. A 12k-row full-write replay now
  completes successfully.
- **Server-side snapshots for updates.** Before the apply loop mutates a
  facility, all touched facility IDs are copied into a temp table and one SQL
  statement builds the pre-release state (`to_jsonb` for the facility and each
  child table, with geometry as WKT). This replaces per-facility child loading
  in the prefetch; existing snapshots win on conflict. Geometry text matches the
  Python serializer (`POINT (lon lat)`).
- **Bounded sector evidence.** The runner no longer loads every
  `health.accreditations` sector code. The facility IDs touched by the release
  are staged in a temp table and joined to accreditations in one query, keeping
  the same accumulated G/P sector semantics without a registry-wide preload.
- **Bounded PSGC resolution.** The apply loop no longer preloads every code in
  the geographic release. Only the distinct codes claimed by the current
  candidates are copied into a temp table and joined against
  `geo.administrative_units`.
- **Canonical child writes.** Attribute assertions are streamed through binary
  `COPY` with native UUIDv7 and text frames instead of text-mode `write_row`.
  Rollback snapshots for facilities created during a bulk release are queued in
  memory and written once per flush batch with `COPY` into a temp table plus
  `INSERT ... SELECT ... ON CONFLICT DO NOTHING`; created snapshots are minimal
  (`was_created=true`, `state=NULL`) because a new facility has no pre-release
  children. Direct `capture_facility_snapshot()` behaviour and existing-facility
  snapshots are unchanged.
- **Binary-COPY staging.** Native UUIDv7, canonical JSONB, and hash encoders
  build PostgreSQL COPY frames that stream into `tmp_stage_records`; one
  `INSERT ... ON CONFLICT (release_id, source_record_key) DO UPDATE` reconciles
  `source.records`, preserving existing IDs and their facility links. Unchanged
  flags are computed set-wise before the upsert. No `SourceRecord` ORM objects
  are pending during the insert; the apply loop receives lightweight ID-only
  records. Verify with `apps/ingestion/tests/test_binary_copy_staging.py` and the
  exact `test_golden_replay.py` snapshot.
- **Synchronous acquisition only.** The async acquisition pool was removed;
  every connector fetches through the sync `HttpAcquirer` (conditional GETs,
  retries, identified user agent, blocker rules; never bypasses access
  controls).
- **Native parsers, same contracts.** When `philfacilities_native` is built,
  the OSM GeoParquet adapter streams only the columns it uses (never the binary
  `geom` column), the DOH NHFR adapter streams typed XLSX cells through
  `calamine`, the DepEd Bukas adapter streams wide CSV rows through the Rust
  `csv` reader (BOM and quoted cells preserved), and the DepEd EBEIS adapter
  streams the first HTML table through a Rust tokenizer (entity decoding,
  header normalization and `_table_row` ordinals preserved). A PDFium text-line
  extractor loads pypdfium2's bundled `libpdfium.so` and is gated against the
  synthetic PhilHealth PDFs; the production adapter still uses pdfplumber's
  ruled-table geometry until real-file table parity is proven. Both preserve `parser_version`, `schema_version`, source-row
  references, raw payloads, and the pure-Python fallback adapters. Their output
  is gated by `apps/ingestion/scripts/parser_parity.py` against every preserved release before
  wiring; a mismatch must fail closed.
- **Scratch rebuilds.** `ingest source run --bulk-rebuild` drops the nine
  read-side trigram/`tsvector` GIN indexes for the run (it never touches unique
  indexes), applies with `synchronous_commit` off, rebuilds the indexes once
  with parallel maintenance workers, and only then refreshes both views. The
  exit path restores indexes even after a failed run. Use it only for a national
  rebuild from an empty database, never for an incremental update.
- **Shared binary COPY staging.** `bulk_copy.stage_rows()` stages plain mappings
  in a session TEMP table for set-based inserts. Geography releases use it for
  administrative units and crosswalks; assertion backfill uses it to insert
  reconstructed claims without one ORM object per claim.
- **Set-based fusion.** `build_attribute_fusions()` streams an ordered scalar
  projection of assertions (no ORM graph) and reduces one facility/attribute
  group at a time, so peak memory is bounded by the largest group rather than
  the whole batch. Derived rows are written with one binary COPY + upsert.
  Selection authority, conflict handling, and review fields are unchanged.
- **Set-based merge child moves.** `merge_match_candidate()` now COPYs the moved
  child row IDs into a temp table and moves each table with one UPDATE instead
  of per-row ORM assignments. Current-location rows are closed on the retiring
  facility before the move so the partial unique index is never violated; the
  recorded `moved_ids`/snapshots used by undo are unchanged.
- **Set-based slug normalization.** Collision decisions still use the evolving
  in-memory slug set, but renames, retired-slug aliases, and change events are
  staged as plain tuples through binary COPY temp tables and applied with one
  UPDATE/INSERT per table. The identity map is expired after the pass so callers
  see the new slugs.
- **Set-based PSGC extraction.** `domain/psgc_fill.py` projects only the code/name keys
  the resolver can use from `source.records.raw_payload` inside PostgreSQL
  (`jsonb_build_object`), so a national pass never loads full raw documents into
  Python. Leading-zero strings, JSON nulls, and the nested `tags` object are
  preserved; the existing conservative resolution rules are unchanged.
- **Set-based spatial fill.** `domain/psgc_spatial_fill.py` subdivides and GiST-indexes
  resolved OSM boundaries in a temp table, COPYs current location points, and
  joins them with `ST_Covers` in one query. The existing deepest-code and
  ancestor-consistency rules are applied to the matched rows; no polygon WKB is
  decoded into Shapely in the ingest process. A parity test compares the SQL
  lookup with the reference `BoundaryIndex`.
- **Set-based finishing passes.** `location_preference.py` ranks OSM candidates
  and current rows in one query, then retires, promotes, and writes change
  events/assertions in four set-based statements; a fixed cost regardless of
  batch size. Displaced locations remain as history with their provenance.
- **Ordered keys.** High-volume tables use RFC 9562 UUIDv7 primary keys
  (`philfacilities_api.uuid7.uuid7` in the ORM, `public.gen_uuidv7()` for
  set-based SQL inserts). The redundant GeoAlchemy spatial index on
  `core.facility_locations.geom` was dropped; `ix_core_facility_locations_geom`
  remains the single GiST index. See migration `0036_uuidv7_and_geom_index`.

## 13. Read projection refresh (2026-12-03)

After a successful publication the existing `refresh_coverage_after_publication`
hook refreshes `api_field_coverage`, `stats.search_terms`, `api_map_cells`,
`api_statistics`, `api_coverage_dimensions`, and `api_coverage_regions` on
independent connections (two workers). Each refresh is best-effort: a failure
is logged and never fails publication or rolls back canonical data. The shared
`stats.api_read_state.refreshed_at` is advanced only when every refresh has
succeeded, so a partial failure leaves a conservative old data version.
Refreshes use a fresh autocommit connection because `REFRESH MATERIALIZED VIEW
CONCURRENTLY` cannot run inside a transaction block.
