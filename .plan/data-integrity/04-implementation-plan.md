# Implementation plan: phases, files, migrations, and gates

> **Status**: Proposed 2026-12-03.
> **Rule**: one phase is one reviewable change set. Do not mix a migration, a correction batch, and
> a campus pilot in one commit.
> **Per-phase detail**: [`plans/`](plans/). This document is the index and dependency map.

## 1. Dependency graph

```text
Phase 0  baseline
   │
   ▼
Phase 1  determinism harness
   │
   ├──────────────► Phase 6  verification loop (can start after Phase 1 on a frozen snapshot)
   │
   ▼
Phase 2  curated corrections
   │
   ▼
Phase 3  identity decisions + relationship-safe merge
   │
   ▼
Phase 4  campus registry + UPLB slice
   │
   ▼
Phase 5  campus discovery at scale
   │
   ▼
Phase 7  rollout and hardening
```

Phase 6 can run in parallel with Phases 2-5 only if it reads a frozen snapshot and does not modify
canonical data. Phase 7 is the only phase allowed to close the plan.

## 2. Phase summary

| Phase | Goal | Migration | New command surface | Exit gate |
|---|---|---|---|---|
| 0 | Baseline and guardrails | none | none | Baseline and UPLB case saved; no code changes |
| 1 | Determinism harness | none | `build manifest`, `build verify` | Two fixture builds produce the same hash |
| 2 | Curated corrections | `0044_curated_authority` | `curated validate`, `curated apply --only corrections` | Correction survives replay and rebuild; conflict fails |
| 3 | Identity + safe merge | none | `curated apply --only identity` | UPLB parent and CAS merged; no orphan; undo works |
| 4 | Campus registry + UPLB | none | `campus ingest`, `campus reconcile`, `campus coverage` | 1 UPLB parent, 11 children, 1 CAS, coverage report |
| 5 | Campus discovery | none | `campus coverage` (full) | Every candidate classified; top 500 progress reported |
| 6 | Verification loop | none | audit commands or scripts | 100-record pilot, α, calibration, weighted estimate |
| 7 | Rollout | none | `build run` | `just check`, integration, determinism, full rebuild |

## 3. Phase 0: baseline and guardrails

**Goal**: freeze the starting point and make the UPLB case reproducible. No code changes.

**Steps**:

1. Inspect `git status`. If the tree is dirty, ask the user before checkpointing. Do not reset or
   discard uncommitted work.
2. Save `var/reports/data-integrity/baseline-counts-2026-12-03.txt` with the queries in
   [01-baseline.md](01-baseline.md) §5.
3. Save the UPLB before-state: parent rows, child rows, all three CAS records, locations, PSGC
   coverage.
4. Confirm the schema head is `0043_location_current_psgc` and record it.
5. Record the source releases and checksums used by the snapshot (`release-manifest`).
6. Write a short phase-0 note under `var/reports/data-integrity/phase-0.md`.

**Gate**:

- baseline file exists and is reproducible;
- UPLB before-state is saved;
- no application code or schema changed;
- the user has approved the checkpoint plan.

**Rollback**: none needed; this phase writes only generated evidence.

## 4. Phase 1: determinism harness

**Goal**: prove that the same inputs produce the same canonical content, before adding new inputs.

**New files**:

- `apps/ingestion/philfacilities_ingest/pipeline/build_manifest.py`
  - `facility_key(session, facility_id)` or a batched key map;
  - `iter_logical_rows(session)` in a fixed order;
  - `logical_content_hash(session) -> str`;
  - `build_manifest(session, output_path, replay_manifest=None)`;
  - `verify_manifest(session, manifest_path) -> dict`.
- `apps/ingestion/philfacilities_ingest/commands/build.py`
  - Typer commands `manifest` and `verify`.
- `apps/ingestion/tests/test_build_manifest.py`
  - fixture build twice; same hash;
  - change one canonical field; different hash;
  - unlinked published facility; build fails;
  - UUID and timestamp changes; same hash.

**Steps**:

1. Implement the stable key exactly as specified in
   [02-target-architecture.md](02-target-architecture.md) §7.1.
2. Implement the hash stream with canonical JSON (`sort_keys=True`, separators `(",", ":")`),
   sorted by facility key and then by relationship/fusion key.
3. Include the input checksums from the existing release manifest and from `data/curated/` once it
   exists. In Phase 1, `data/curated/` may be empty; the manifest records an empty list.
4. Add `build manifest` and `build verify` to `cli.py` registration order.
5. Add a `just build-verify` recipe if the justfile pattern allows it.
6. Document the hash scope in `docs/testing.md` and `docs/operations.md` (or the closest existing
   section).

**Gate**:

```bash
uv run pytest apps/ingestion/tests/test_build_manifest.py -q
philfacilities-ingest build manifest --output var/reports/data-integrity/build-manifest-a.json
philfacilities-ingest build manifest --output var/reports/data-integrity/build-manifest-b.json
# the logical_hash fields must be equal
philfacilities-ingest build verify --manifest var/reports/data-integrity/build-manifest-a.json
```

**Rollback**: remove the new module and commands; no schema change.

## 5. Phase 2: curated corrections

**Goal**: make a reviewed field correction a replayable input, not a one-off CLI action.

**Migration**:

```text
apps/api/migrations/versions/0044_curated_authority.py
  down_revision = "0043_location_current_psgc"
  upgrade: drop and recreate the authority_level check with 'curated'
  downgrade: restore the four-value check after ensuring no curated rows remain
```

**New files**:

- `data/curated/README.md`
- `data/curated/schema/correction.schema.json`
- `data/curated/corrections/2026-12-03-pilot.jsonl` (one or two low-risk pilot records)
- `apps/ingestion/philfacilities_ingest/domain/curated.py`
  - `load_curated_files(path)`;
  - `validate_corrections(records)`;
  - `resolve_curated_target(session, ref)`;
  - `apply_attribute_correction`, `apply_name_correction`, `apply_location_correction`;
  - `curated_dataset_release(session, dataset_slug, content)`.
- `apps/ingestion/philfacilities_ingest/commands/curated.py`
  - `curated validate`;
  - `curated apply --only corrections`.
- `apps/ingestion/tests/test_curated_corrections.py`.

**Changed files**:

- `packages/core/philfacilities_core/db/models/source.py` — update the check constraint text to
  include `curated` so the model and the database stay in sync.
- `apps/ingestion/philfacilities_ingest/domain/fusion.py` — add `curated: 4.0` and
  `confirmed` handling.
- `apps/ingestion/philfacilities_ingest/sources/registry_data.py` — add the curated agency and the
  three datasets.
- `apps/ingestion/philfacilities_ingest/cli.py` — register the new commands.
- `packages/core/philfacilities_core/domain/corrections.py` — keep `CORRECTABLE_ATTRIBUTES` as the
  intake allowlist; the curated allowlist is a separate, explicit set in `domain/curated.py`.

**Steps**:

1. Add the migration and test upgrade/downgrade on a scratch database.
2. Add the curated agency/datasets with `authority_level='curated'`.
3. Implement strict validation: unique IDs, evidence URL, reviewer role, observed value, allowed
   attribute, allowed vocabulary, no duplicate active target/attribute.
4. Implement the deterministic release: content hash label, reuse on identical checksum, new release
   on change.
5. Apply attribute corrections through the assertion + canonical write + change event path.
6. Apply name corrections without changing the slug; add the old slug as an alias.
7. Apply location corrections as a new current row; demote the old row; record a change event.
8. Rebuild fusion for the touched facilities after the correction.
9. Add `curated validate` to the pre-build checks and document the failure codes.

**Gate**:

```bash
uv run pytest apps/ingestion/tests/test_curated_corrections.py -q
philfacilities-ingest curated validate --path data/curated
philfacilities-ingest curated apply --path data/curated --only corrections --apply
# run it a second time: no new assertion, no new change event, same counts
```

**Rollback**: downgrade the migration only after deleting the curated release rows; keep the
curated files. A code rollback must not delete source records.

## 6. Phase 3: identity decisions and relationship-safe merge

**Goal**: merge duplicate parents and children without losing relationship edges.

**New files**:

- `data/curated/identity/2026-12-03-uplb.jsonl`
- `data/curated/schema/identity.schema.json`
- `apps/ingestion/philfacilities_ingest/domain/curated_identity.py`
- `apps/ingestion/tests/test_curated_identity.py`
- `apps/ingestion/tests/test_relationship_merge.py`

**Changed files**:

- `apps/ingestion/philfacilities_ingest/domain/matching.py`
  - add relationship remap before tombstoning;
  - record the pre-merge relationship rows in the audit;
  - handle self-loops and duplicate edges;
  - enforce the one-parent rule;
  - restore relationships in `undo_match_merge`.
- `apps/ingestion/philfacilities_ingest/commands/curated.py` — `--only identity`.

**Steps**:

1. Implement the remap algorithm in [02-target-architecture.md](02-target-architecture.md) §5.
2. Add the relationship rows to the merge audit (`moved_ids`, `before` state, `deduplicated`).
3. Add the undo path and a test that merges, undoes, and compares both facilities' edges.
4. Implement curated identity resolution:
   - exact refs only;
   - no-op when all refs resolve to the survivor;
   - find/create an accepted `match_candidates` row with `match_method='curated_identity'`;
   - call `merge_match_candidate`.
5. Add the three UPLB decisions:
   - OSM parent → CHED/Wikipedia parent;
   - OSM CAS relation → Wikipedia CAS;
   - OSM CAS way → Wikipedia CAS.
6. Run the decisions twice; the second run must be a no-op.

**Gate**:

```bash
uv run pytest apps/ingestion/tests/test_curated_identity.py apps/ingestion/tests/test_relationship_merge.py -q
philfacilities-ingest curated apply --path data/curated --only identity --apply
# UPLB parent count = 1; CAS count = 1; child edges = 9; no edge on a tombstone
```

**Rollback**: undo the merge through the audited undo path; do not delete the tombstone. If the
undo fails, stop and report.

## 7. Phase 4: campus registry and the UPLB slice

**Goal**: make a campus manifest the reviewed source of parent/child edges, and finish UPLB.

**New files**:

- `data/curated/campuses/uplb.json`
- `data/curated/schema/campus.schema.json`
- `apps/ingestion/philfacilities_ingest/sources/adapters/curated_campus.py`
  - reads local manifests;
  - emits parent/child candidates with exact refs;
  - creates missing children from the official unit list;
  - sets `link_only`/`enrichment_only` appropriately so an existing facility is never renamed.
- `apps/ingestion/philfacilities_ingest/domain/campus.py`
  - `load_campus_manifest`;
  - `validate_campus_manifest`;
  - `resolve_campus_refs`;
  - `reconcile_campus`;
  - `classify_campus_candidates`;
  - `campus_coverage_report`.
- `apps/ingestion/philfacilities_ingest/commands/campus.py`
  - `campus ingest`;
  - `campus reconcile`;
  - `campus coverage`.
- `apps/ingestion/tests/test_campus_manifest.py`
- `apps/ingestion/tests/test_campus_uplb.py`

**Changed files**:

- `apps/ingestion/philfacilities_ingest/cli.py` — register the campus commands.
- `apps/ingestion/philfacilities_ingest/pipeline/finalize.py` — optionally add a `campus_reconcile`
  pass after the merge stages so a full finalize includes it; keep the standalone command.
- `justfile` — add `just campus-coverage` if useful.

**Steps**:

1. Add the UPLB manifest with 11 units:
   - 9 existing `PARENT_OF` refs;
   - CPAf (`osm:relation/10758935`) and Graduate School (`osm:way/37331969`) by exact OSM ref;
     both records already exist, so UPLB creates no children.
2. Implement parent resolution: all parent refs must resolve to one facility after Phase 3.
3. Implement child resolution: each unit's refs must resolve to one facility; otherwise fail.
4. Implement creation for missing units with the inheritance rules in
   [02-target-architecture.md](02-target-architecture.md) §6.3; cover it with a fixture campus,
   not UPLB.
5. Implement `PARENT_OF` upsert with evidence containing `campus_key`, `unit_key`, `source_url`,
   `as_of`, and `manifest_sha256`.
6. Implement child PSGC inheritance: new location row with the parent PSGC, same point if present,
   `method='campus_parent_psgc'`; no point if the child has none.
7. Implement coverage classification for the candidate universe.
8. Generate `var/reports/data-integrity/campus-coverage-<build>.json`.

**Gate**:

```bash
uv run pytest apps/ingestion/tests/test_campus_uplb.py -q
philfacilities-ingest campus ingest --path data/curated/campuses
philfacilities-ingest campus reconcile --path data/curated/campuses --apply
philfacilities-ingest campus coverage --output var/reports/data-integrity/campus-coverage.json
# UPLB: 1 parent (PSGC 0403411012), 11 children (11 with a point), 1 CAS,
# 0 children without a PSGC, 0 edges on tombstones
```

**Rollback**: remove the manifest edges with a superseding manifest, or undo the merge. Never delete
a created child that has source links; mark it `internal` with a reason if it was created in error.
UPLB creates no children; its two previously unlinked units are linked by exact OSM ref.

## 8. Phase 5: campus discovery at scale

**Goal**: find every multi-facility campus candidate and classify it.

**New files**:

- `apps/ingestion/philfacilities_ingest/domain/campus_discovery.py`
  - candidate generation from HEIs, units, OSM, names, and existing manifests;
  - deterministic candidate keys;
  - priority score (enrollment, official list availability, number of units, source count);
  - draft manifest generation for review.
- `apps/ingestion/tests/test_campus_discovery.py`
- `data/curated/campuses/` — batch manifests, one file per campus.
- `var/reports/data-integrity/campus-coverage-<build>.json` (generated).

**Steps**:

1. Generate candidates. Do not auto-link. Write one `quality.issues` row or coverage row per
   candidate with the evidence that made it a candidate.
2. Rank by priority. Start with the top 500 HEIs by enrollment or by official unit list size.
3. For each priority campus, collect the official unit list, extract the units, and draft a
   manifest with exact refs.
4. Human-review the draft. The reviewer confirms the parent, the units, and the evidence.
5. Run `campus ingest` and `campus reconcile` for the batch.
6. Re-run coverage. The unresolved list must name the missing evidence for each campus.
7. Only after the top 500 is stable, expand to the long tail.

**LLM use in this phase**:

- The LLM may extract a candidate unit list from an official page.
- A human must verify every unit and every exact ref.
- The LLM may not create a child, a coordinate, or a parent link.
- The extraction prompt and model version are recorded in the manifest's `extraction` block.

**Gate**:

- every candidate has a classification and a reason;
- no name-only link;
- no child with a fabricated location;
- the report shows linked/single_unit/unresolved/not_a_campus counts and the top-500 linked share;
- a sample of 30 linked campuses is manually checked against their official lists.

Implementation status 2026-12-04: the census, 30 reviewed manifests, finalize integration, and
tests are complete. The 30-linked-campus sample passes with 108 `PARENT_OF` edges across 30
parents. The 4,351 unresolved candidates are the Phase 6 backlog and stay in the census with a
class, reason, missing evidence, and owner.

Implementation status 2026-12-10: `domain/audit.py` + `audit` commands, provenance census,
estimators, agreement, and calibration are implemented and unit/integration tested; the census
is clean (P1–P10 = 0) and the 100-record pilot is labeled under a user-authorized agent-labeling
override (two blind agent passes + browser-evidence adjudication; not human gold):
facility_type accuracy 0.962, other fields 1.000 under the missing≠wrong rules, α missed 0.80
on facility_type/ownership (instrument revised), calibration **triage_only** on all fields.
Duplicate-rate and area-coverage estimates (Parts E/F) remain undone and unclaimed. Evidence in
`var/reports/data-integrity/phase-6/`.

## 9. Phase 6: verification loop

**Goal**: turn [03-verification-program.md](03-verification-program.md) into tooling and a pilot.

**New files**:

- `apps/ingestion/philfacilities_ingest/domain/audit.py`
  - sampling frame and strata;
  - deterministic sample selection with a seed;
  - weight calculation;
  - accuracy and coverage estimators;
  - provenance invariant runner.
- `apps/ingestion/philfacilities_ingest/commands/audit.py`
  - `audit sample`;
  - `audit provenance`;
  - `audit accuracy`;
  - `audit coverage`;
  - `audit llm-calibration`.
- `apps/ingestion/tests/test_audit_sampling.py`
- `var/reports/data-integrity/gold/` (generated labels, not committed if they contain sensitive
  data; otherwise commit only the de-identified labels).

**Steps**:

1. Implement the provenance invariants and run them on the current build.
2. Draw the 100-record pilot with a fixed seed and a recorded frame hash.
3. Label with two reviewers; compute agreement; adjudicate.
4. Run the LLM on the pilot; calibrate; report ECE, sensitivity, specificity, abstention.
5. Compute weighted estimates with confidence intervals.
6. Write the pilot report and the limitations.
7. Only then decide whether the LLM is used at scale.

**Gate**:

- 100 records labeled;
- α ≥ 0.80 for the categorical fields, or the instrument is revised;
- calibration report exists;
- weighted estimate has a confidence interval and a sample-size statement;
- no LLM label is used as ground truth.

Implementation status 2026-12-09: `pipeline/build.py::run_build`, `build run`, and ADR 0016 are
implemented; determinism/campus/curated gates run in the test suite and `build verify` passes
against the Phase 5 manifest. The clean-rebuild proof is **not** complete: the full finalize dry
run is memory-blocked in the identity passes on the current host (see Phase 5 evidence), so the
plan stays open.

## 10. Phase 7: rollout and hardening

**Goal**: make the whole thing one command, prove a clean rebuild, and close the plan.

**New files**:

- `apps/ingestion/philfacilities_ingest/pipeline/build.py`
  - `run_build(session, replay_manifest, curated_path, apply)`;
  - the stage order from [02-target-architecture.md](02-target-architecture.md) §2;
  - `finalize_data` is called twice: once before curated identity (automatic merges) and once after
    campus ingest (to normalize newly created units). The second call must be idempotent for rows
    that did not change.
- `apps/ingestion/philfacilities_ingest/commands/build.py` — add `build run`.
- `docs/decisions/0016-curated-inputs-and-campus-hierarchy.md` (ADR).
- `apps/ingestion/tests/test_build_pipeline.py`
- `justfile` — `just build`, `just build-verify`, `just campus-coverage`.

**Steps**:

1. Implement `build run` as an orchestrator, not a second implementation of each stage.
2. Add the determinism gate to CI: fixture build twice, compare hash.
3. Add the campus gate to CI: UPLB invariants and the no-orphan merge test.
4. Run a clean rebuild from preserved releases plus `data/curated/` in a scratch database.
5. Compare the logical hash with the reference build.
6. Update the docs and the ADR.
7. Write release notes with the coverage and limitations.

**Gate**:

```bash
just check
uv run pytest --require-integration
philfacilities-ingest build run --replay-manifest <pinned> --curated data/curated --apply
philfacilities-ingest build verify --manifest var/reports/data-integrity/build-manifest.json
```

The phase closes only when the clean rebuild matches, the campus invariants hold, and the docs
describe the final behaviour.

## 11. Files changed by phase (summary)

| Phase | Core code | Tests | Data | Docs |
|---|---|---|---|---|
| 0 | none | none | generated evidence | phase note |
| 1 | `pipeline/build_manifest.py`, `commands/build.py` | `test_build_manifest.py` | none | `docs/testing.md` |
| 2 | `domain/curated.py`, `commands/curated.py`, `domain/fusion.py`, `sources/registry_data.py`, migration | `test_curated_corrections.py` | `data/curated/corrections/` | `docs/ingestion.md`, `docs/data-model.md`, `docs/data-policy.md` |
| 3 | `domain/curated_identity.py`, `domain/matching.py`, `commands/curated.py` | `test_curated_identity.py`, `test_relationship_merge.py` | `data/curated/identity/` | `docs/data-model.md`, `docs/methodology.md` |
| 4 | `domain/campus.py`, `sources/adapters/curated_campus.py`, `commands/campus.py`, `pipeline/finalize.py` | `test_campus_manifest.py`, `test_campus_uplb.py` | `data/curated/campuses/` | `docs/data-model.md`, `docs/data-dictionary.md`, `docs/ingestion.md` |
| 5 | `domain/campus_discovery.py` | `test_campus_discovery.py` | batch manifests | `docs/methodology.md` |
| 6 | `domain/audit.py`, `commands/audit.py` | `test_audit_sampling.py` | gold labels (generated) | `docs/methodology.md` |
| 7 | `pipeline/build.py`, `commands/build.py` | `test_build_pipeline.py` | none | ADR + all touched docs |

## 12. Change-size guidance

- Phase 1: small, no migration.
- Phase 2: medium, one migration, one new domain module.
- Phase 3: medium-high risk; the merge path is shared by every identity operation.
- Phase 4: medium; the campus adapter is new but reuses the existing candidate path.
- Phase 5: large data effort, small code effort per batch.
- Phase 6: medium; statistical code needs tests with known-answer fixtures.
- Phase 7: small code, high verification value.

If a phase grows beyond one reviewable change set, split it by file boundary, not by mixing
unrelated behaviour.
