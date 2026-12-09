# Testing and quality gates

> **Purpose**: Describe the test layers, commands, fixtures, contract checks, and CI gates.
> **Audience**: Contributors adding or changing behavior, and agents verifying a change.
> **See also**: [Contributing](contributing.md) · [Getting started](getting-started.md) · [Public API](api.md)

A passing API test is not proof that source data is correct. The suite has separate layers for parser behavior, pipeline idempotency, data integrity, identity resolution, rights, the API contract, and the web experience.

## 1. Layout

| Path | Coverage |
|---|---|
| `apps/ingestion/tests/` | Adapter contract, parser/golden replay, registry integrity, pipeline idempotency, fusion, matching/merge, manifest, LGU inventory, source report, stats |
| `packages/mcp/tests/` | MCP client boundary, curated tool surface, tool/contract checks, stateless HTTP transport |
| `tests/` | API contract and integration, rights, identity matching, inclusion model, population/PSGC, release rollback, scheduling, discovery/scraper, storage integrity, source candidates/inventory, validation gates, pipeline hardening, domain source tests |
| `apps/api/tests/contract/`, `apps/ingestion/tests/`, `tests/fixtures/` | OpenAPI/client drift fixtures, data-quality invariants, PostGIS fixtures |
| `apps/website/e2e/` | Playwright end-to-end, accessibility, responsive, CSP, keyboard tests |
| `conftest.py` | Test database setup/reset and application settings isolation |

## 2. Commands

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest --require-integration
uv run pytest --require-integration -q --cov --cov-fail-under=60

pnpm lint
pnpm typecheck
pnpm build
pnpm --filter @philfacilities/website test:e2e

uv run python scripts/check_markdown_links.py

# Optional native encoder crate (pure-Python fallbacks need neither command)
cargo test --manifest-path apps/ingestion/rust/philfacilities-native/Cargo.toml
just native-build   # maturin develop --release --features python; enables HAS_NATIVE parity tests

# Exact row/cell parity for native readers against preserved var/raw releases
uv run python apps/ingestion/scripts/parser_parity.py --parser all --limit 2
uv run python apps/ingestion/scripts/parser_parity.py --parser geoparquet
uv run python apps/ingestion/scripts/parser_parity.py --parser csv
uv run python apps/ingestion/scripts/parser_parity.py --parser html
uv run python apps/ingestion/scripts/parser_parity.py --parser pdf
```

The Rust crate's unit tests cover PostgreSQL COPY frames, EWKB points, JSONB bytes, canonical SHA-256, UUIDv7 monotonicity, Arrow struct/null conversion, and XLSX cell types. `apps/ingestion/tests/test_native_bridge.py` and `test_native_parsers.py` verify the pure-Python fallbacks and, when the extension is installed, compares native output against the Python contract. `apps/ingestion/scripts/parser_parity.py` is the stricter gate: it walks `var/raw`, hashes every row from both readers with the pipeline's canonical JSON hash, reports the first mismatches, writes evidence to `var/reports/parser-parity.json`, and exits non-zero on any divergence. Fail closed on a mismatch; do not wire that reader into an adapter. Float payloads stay on the Python path because Rust's float formatter can differ from `json.dumps`; hashes must not churn.

`just check` runs lint, typecheck, pytest, build, and the link check; `just test-required` runs the suite with the integration guard CI uses. Mypy is deliberately scoped in `pyproject.toml` to four ingest core modules (`contracts.py`, `storage.py`, `replay.py`, `pipeline/locking.py`); widen it module by module. The coverage floor (60%) is measured on the full suite under Python 3.12 including integration tests; the 3.14 leg runs without `--cov` because coverage is unreliable with the SQLAlchemy C-extension.

Focused runs:

```bash
uv run pytest apps/ingestion/tests/test_parsers.py -q
uv run pytest apps/ingestion/tests/test_adapter_contract.py -q
uv run pytest apps/ingestion/tests/test_campus_discovery.py apps/ingestion/tests/test_campus_manifest.py apps/ingestion/tests/test_campus_uplb.py apps/ingestion/tests/test_finalize.py -q
uv run pytest apps/api/tests/contract/test_api_contract.py -q
uv run pytest packages/mcp/tests -q
uv run pytest tests/test_pipeline_reprocess.py -q
uv run pytest -m "not integration"
```

## 3. Test database

Integration tests use a dedicated PostgreSQL/PostGIS database:

```bash
docker compose -f infra/compose.yaml --profile test up -d test-db
```

Default URL: `postgresql+psycopg://philfacilities:philfacilities@localhost:54330/philfacilities_test`; override with `PHILFACILITIES_TEST_DATABASE_URL`. `conftest.py` enforces that the name ends in `_test`, drops and rebuilds all schemas at session start, and isolates settings before application modules load. Integration tests skip when the database is unavailable so parser/unit tests stay runnable without Docker. Never point the test URL at the working database.

**Integration guard.** A missing database would otherwise produce a green build with every integration test skipped. `--require-integration` makes it a hard failure and also fails when a filter typo deselects every integration test.

CI runs `pytest --require-integration` on Python 3.12 and 3.14 in four required jobs plus a single `ci-ok` aggregate that branch protection targets:

| Job | Checks | Python |
|---|---|---|
| `quality` | Ruff lint/format, mypy, Markdown links | 3.14 |
| `python-tests` | Full suite with integration guard; coverage floor on 3.12 only | 3.12, 3.14 |
| `web` | Generated-client drift, ESLint, TypeScript, production build | Node 24 |
| `e2e` | Migrations, synthetic demo, Playwright functional/accessibility checks | 3.14 / Node 24 |

`tests/test_test_harness.py` verifies the flag and workflow invariants. Dependency audits are advisory and run weekly in `.github/workflows/dependencies.yml`.

## 4. Markers

| Marker | Meaning |
|---|---|
| `integration` | Requires a live PostgreSQL/PostGIS database |
| `contract` | Checks the public API contract |
| `data_quality` | Validates source-data invariants |

Use `-m "not integration"` for a fast local pass.

## 5. What the layers prove

- **Adapter/parser tests**: deterministic output and preserved `raw_payload`; schema-drift failure on missing/renamed columns; row references on issues; no invented coordinates, PSGC codes, or status; locale-aware dates/numbers and null semantics; golden replay for critical tables.
- **Pipeline tests**: unchanged checksum → skip; parser-version change reprocesses; failed/empty/below-floor new releases are quarantined while the previous release stays public; failed reprocess of a published release keeps it published; discovery exceptions are `failed`, not skips; second worker fails fast; killed runs resume; replay verifies SHA-256 and recovers stored dataset context; rollback restores canonical state including contacts.
- **Identity and fusion tests**: exact IDs match deterministically; name-only similarity never auto-merges; same name in different LGUs stays separate; ambiguous pairs queue; accepting is separate from merging; rejected pairs are not re-queued; pending resolution merges only still-qualifying pairs; merges move evidence and leave a `merged` tombstone; relationship edges are moved, deduplicated, or collapsed, a second parent fails, and undo restores them; curated identity decisions resolve exact refs, reject tombstones, merge every duplicate, and replay as a no-op; unique-contact and undo rules hold; fusion keeps conflicts, requires two distinct agencies for `agreed`, lets official claims outrank frequent community ones, and applies only the safe allowlist.
- **Campus tests**: a manifest is the only writer of `PARENT_OF`; exact refs are required and a name-only candidate never links; candidate keys are stable and a manifest replaces a facility key predictably; a multi-source facility is one candidate; tombstones never enter the census; every candidate has a class, reason, missing evidence, and owner; a suspected unit with no children is evidence under its parent, not a second row; OSM `university`/`college` queues a draft while `school` does not; same-area discovery needs a shared PSGC; legacy edges stay unresolved until a manifest; the top-500 linked share is computed; LLM drafts require a reviewer, model, prompt hash, and date; UST and UPLB reconcile to 14 and 11 children with a PSGC and point on every child, and a replay creates nothing.
- **Finalize tests**: reviewed corrections and identity decisions run before every other pass; the CLI and approved-group runner pass the repository curated/campus/coverage defaults while a library caller without paths skips them; the coverage report is written after the campus reconcile.
- **Rights and validation gates**: explicit vocabulary; `publicly_available_verified` public-compatible; rights alone insufficient without an approved gate; restricted/internal/quarantined evidence never appears publicly; latest-release membership; internal releases cannot rewrite public facilities; manual publication requires a reviewer; alerts post only failed rows; raw stores reject tampered bytes.
- **API tests**: OpenAPI matches `app.openapi()` and is read-only; error envelope, request IDs, spatial bounds; search/filters/pagination/provenance/domain endpoints; statistics agree with inventory; restricted accreditations never leak; monitoring uses one latest row per dataset; CSV/Parquet parity; CORS, rate limits, ETags, download gating. Smart search adds the golden typo/abbreviation probe set, relevance ordering, intent chips and removal, did-you-mean, suggest endpoint, v1/v2 cursor isolation, index availability, and a guard that internal records never appear in suggestions.
- **MCP tests**: client allowlist, null preservation, sanitized errors; curated read-only tools; payload passthrough under `result`; every tool path/argument exists in OpenAPI; stateless HTTP and host validation. None needs a database or live API.
- **Web tests**: directory search/filters, typo search, typeahead selection, did-you-mean banner, removable intent chips, profile, map selection, mobile navigation, source/data/methodology pages, error/empty states; the methodology page keeps its stage guardrails, accessible exact-value tables and audit walkthrough; keyboard reachability, skip link, 3px focus ring, Escape-to-close with focus return; hydration marker before interactive tests; axe on public pages; CSP nonce on every script with no `unsafe-inline`; same-origin API proxy and root redirect; responsive screenshots; design-token regressions; directory usable with tiles failing; low-precision markers do not imply precise locations.

Contract tests run without a live database; integration tests need the test database.

## 6. Fixtures

```bash
uv run philfacilities-ingest generate-fixtures
```

Deterministic synthetic fixtures and their checksum manifest live in `apps/ingestion/fixtures/`. They are for tests and demos only; every synthetic facility, dataset, and release is labelled. The working database is real publication-approved data.

## 7. Determinism gate

The canonical snapshot has a stable logical key and a content hash:

```text
facility_key = "|".join(sorted({f"{agency_code}:{source_entity_id}" for each source ref}))
```

Use the set of distinct `(agency_code, source_entity_id)` refs, not one entry per source-link row. A
facility can have several link rows for the same ref across releases; the key must not change when a
replay adds another release. `source_entity_id` is stored verbatim and the agency code is part of the
key because IDs are not guaranteed to be unique across agencies.

The hash is SHA-256 over canonical JSON Lines for published facilities, current locations,
relationships, and fused values. It excludes UUIDs, timestamps, evidence-key ordering, internal
tombstones, and non-public rows. Rows are sorted by stable key; JSON uses sorted keys and compact
separators.

```bash
uv run philfacilities-ingest build manifest -o var/reports/data-integrity/build-manifest.json
uv run philfacilities-ingest build verify --manifest var/reports/data-integrity/build-manifest.json
```

`build manifest` fails with `BUILD_UNLINKED_FACILITY` when a published facility has no source link.
`build verify` recomputes the hash and fails on a changed source release, a changed curated file, a
schema-head mismatch, a logical-hash mismatch, or a relationship endpoint that is not published or
is a merged tombstone. Two builds from the same inputs must report the same `logical_hash`.

Curated corrections have their own replay gate. Run the same apply twice; the second run must report
`applied: 0`, the same number of no-ops, and the same `CURATED-<sha256[:12]>` release. A changed file
must create a new release, and a conflict or observed-value mismatch must fail before any write.

```bash
uv run philfacilities-ingest curated validate --path data/curated
uv run philfacilities-ingest curated apply --path data/curated --only corrections --apply
uv run philfacilities-ingest curated apply --path data/curated --only corrections --apply
```

Curated identity decisions have a separate replay gate. Run the same apply twice; the second run
must report `applied: 0`, `noops` equal to the number of decisions, and no new release, candidate,
source record, or change event. A duplicate ref that still resolves to two facilities fails
`CURATED_REF_AMBIGUOUS`; a merged tombstone fails `CURATED_REF_NOT_FOUND`; a merge that would leave a
child with two parents fails `CURATED_IDENTITY_MERGE_FAILED` before any canonical row moves.

```bash
uv run philfacilities-ingest curated validate --path data/curated --only identity
uv run philfacilities-ingest curated apply --path data/curated --only identity --apply
uv run philfacilities-ingest curated apply --path data/curated --only identity --apply
```

The audit commands measure the build without writing canonical data. `audit provenance` runs the
P1–P10 census (source links, releases, current locations, relationships, `PARENT_OF` endpoints,
tombstones, rights-cleared links, assertion-to-link consistency, geom/lat-lon agreement, and curated
evidence) and exits nonzero on any violation. `audit sample` draws a stratified PPS sample with a
recorded seed and frame hash; `audit accuracy` and `audit agreement` report weighted estimates with
confidence intervals and per-field inter-rater agreement from human gold labels; `audit
llm-calibration` compares model predictions against those human labels (ECE, sensitivity,
specificity, abstention, PPI) and never treats a model label as ground truth. Estimator and sampling
behaviour is pinned by known-answer tests in `test_audit_sampling.py`.

```bash
uv run philfacilities-ingest audit provenance --output var/reports/data-integrity/phase-6/provenance.json
uv run philfacilities-ingest audit sample --n 100 --seed 20261203 --output var/reports/data-integrity/phase-6/sample.json
uv run philfacilities-ingest build run --dry-run   # finalize + provenance + manifest collect, no writes
```

`build run` is the one-command orchestrator over the same stages: `finalize-data` (curated inputs,
geography, identity, fusion, campus reconcile, coverage), then the provenance census, then manifest
collection. In `--apply` mode with `--manifest-output` it also writes and verifies the build
manifest. A failed stage stops later stages and is reported with `ok: false`.

## 8. Data-quality checks

Quality is per attribute and source, not one opaque score. Suite and `/v1/quality` cover required IDs and within-release uniqueness; conflicting names per ID; PSGC existence/hierarchy and preserved leading zeros; coordinate plausibility (flag, do not silently delete); precision/method distribution and mass-duplicate coordinates; missing-vs-zero for beds/population/dates; source-record linkage for every public field; distinct publication/reference/retrieval/processing times; exclusion of blocked/internal evidence; and accurate last-successful-ingestion reporting.

Current counts and open issues come from `/v1/statistics`, `/v1/quality/summary`, and `/v1/coverage`; generated reports go to `var/reports/`. Do not copy volatile counts into documentation.

## 9. Performance

`apps/api/scripts/api_benchmark.py` records p50/p95 latency and response sizes against a running API — a serial smoke benchmark over loopback, **not** a load test. Its scenarios cover health, statistics, the unfiltered and type-filtered facility lists, full/compact list and detail views, relevance search (including `total=false`), suggest, the national and city map clusters, `/within`, `/nearby`, coverage, quality, the source catalogue, and field coverage. Run repeated passes with the same sample count and compare medians; absolute milliseconds are directional when the host is busy.

`apps/api/scripts/api_conditional_probe.py` sends paired `GET`/`If-None-Match` requests and reports each path as `working` (`200 -> 304`), `unstable` (`200 -> 200`), or `error`. `--require-304` turns it into a gate. `apps/api/scripts/check_api_plans.py` captures `EXPLAIN (ANALYZE, BUFFERS)` for the hot read queries with `jit=off`; it is a manually run evidence tool (later wired to a nightly job), not a unit test, because plans depend on real table statistics. Plan assertions are added as each phase lands its intended access path.

Generated JSON and plan files belong under `var/reports/api-perf/`; only the short dated summary is copied to `docs/operations/evidence/`. `apps/ingestion/scripts/ingest_benchmark.py` measures large ingestion workloads. Known pre-launch gaps: a concurrency/load test, bulk-export duration, and production caching.

## 10. Release gates

- **Data release**: source acquired and hashed; parser/schema-drift tests pass; validation thresholds pass; publication decision recorded; identity candidates reviewed; release notes and limitations recorded.
- **API release**: migrations applied to fresh and test databases; contract tests pass; no restricted fields exposed; OpenAPI regenerated and committed; source/provenance/quality fields documented.
- **Web release**: responsive and accessibility tests pass; freshness labels truthful; empty/loading/error states work; reference implementation audited; map attribution and precision warnings visible.
