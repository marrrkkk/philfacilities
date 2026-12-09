# Acceptance and evidence

> **Status**: Phases 0–5 accepted 2026-12-03/04. Phase 6 tooling + census landed 2026-12-09 and
> the pilot was labeled 2026-12-10 under a user-authorized agent-labeling override (agent
> estimates only; facility_type 0.962, α revised on two fields, calibration triage_only).
> Phase 7 orchestrator + ADR landed 2026-12-09; clean-rebuild proof pending (host-memory
> blocker in identity passes).
> **Purpose**: define what "done" means for each phase, the tests that prove it, and the evidence a
> reviewer can inspect without trusting a narrative.

## 1. Test layers

| Layer | Location | What it proves |
|---|---|---|
| Unit | `apps/ingestion/tests/` | Pure functions: schema validation, stable keys, hash canonicalisation, merge remap, coverage classification |
| Integration | `apps/ingestion/tests/`, `tests/` | Database writes, replay, release lifecycle, merge audit, campus resolution |
| Contract | `tests/` | API responses and public fields do not regress |
| Migration | `apps/api/migrations/` | Upgrade and downgrade on a scratch database |
| Determinism | `apps/ingestion/tests/test_build_manifest.py`, `test_build_pipeline.py` | Two builds from the same inputs produce the same logical hash |
| Data invariants | provenance runner | Zero orphan links, zero tombstones in public, zero relationship endpoints missing |
| Audit | `test_audit_sampling.py` | Sampling weights, estimators, and confidence intervals on known-answer fixtures |

Commands:

```bash
just check
uv run pytest --require-integration
uv run pytest apps/ingestion/tests/test_curated_corrections.py -q
uv run pytest apps/ingestion/tests/test_relationship_merge.py -q
uv run pytest apps/ingestion/tests/test_campus_uplb.py -q
uv run pytest apps/ingestion/tests/test_build_manifest.py -q
```

## 2. Phase acceptance matrix

### 2.1 Phase 0: baseline

| Check | Evidence |
|---|---|
| Baseline counts saved | `var/reports/data-integrity/baseline-counts-2026-12-03.txt` |
| UPLB before-state saved | `var/reports/data-integrity/phase-0/uplb-before.json` |
| Schema head recorded | `var/reports/data-integrity/phase-0/schema-head.txt` |
| Release manifest saved | `var/reports/data-integrity/phase-0/release-manifest.json` |
| No code or schema change | `git status` and `git diff --stat` show only generated evidence |

### 2.2 Phase 1: determinism

| Test | Assertion |
|---|---|
| `test_same_inputs_same_hash` | Two builds of the same fixture have equal `logical_hash` |
| `test_changed_value_changes_hash` | Changing one canonical field changes the hash |
| `test_uuid_and_timestamp_ignored` | Recreating rows with new UUIDs/timestamps leaves the hash unchanged |
| `test_duplicate_source_links_do_not_change_key` | Repeated link rows for the same ref produce one key component |
| `test_published_unlinked_facility_fails` | A published facility with no source link fails the build |
| `test_manifest_lists_inputs` | The manifest contains every release checksum and curated file hash |
| `test_verify_detects_changed_input` | Changing a curated file after the manifest makes `verify` exit nonzero |

Gate:

```bash
philfacilities-ingest build manifest --output var/reports/data-integrity/a.json
philfacilities-ingest build manifest --output var/reports/data-integrity/b.json
python - <<'PY'
import json
a=json.load(open('var/reports/data-integrity/a.json'))
b=json.load(open('var/reports/data-integrity/b.json'))
assert a['logical_hash']==b['logical_hash'], (a['logical_hash'], b['logical_hash'])
print(a['logical_hash'])
PY
```

### 2.3 Phase 2: corrections

| Test | Assertion |
|---|---|
| `test_curated_schema_rejects_missing_evidence` | A record without an evidence URL fails validation |
| `test_curated_schema_rejects_unknown_attribute` | An attribute outside the curated allowlist fails |
| `test_duplicate_correction_id_fails` | The same `correction_id` twice fails |
| `test_conflicting_active_corrections_fail` | Two active records for one target/attribute fail before writing |
| `test_observed_value_mismatch_fails` | A stale correction fails rather than overwrite newer evidence |
| `test_attribute_correction_writes_assertion_and_event` | One assertion, one change event, canonical value updated |
| `test_attribute_correction_is_idempotent` | Second apply adds no assertion, event, or row |
| `test_name_correction_keeps_slug_and_adds_alias` | Slug unchanged; old slug present in `core.facility_slug_aliases` |
| `test_location_correction_demotes_old_current` | Exactly one current location; old row retained with `valid_to` |
| `test_correction_survives_replay` | Replay + curated apply restores the corrected value |
| `test_curated_release_reused_on_identical_content` | Same content hash reuses the release; changed content creates a new one |

Gate:

```bash
philfacilities-ingest curated validate --path data/curated
philfacilities-ingest curated apply --path data/curated --only corrections --apply
sql="select count(*) from core.attribute_assertions where review_status='confirmed';"
# first run: n > 0; second run on unchanged input: same n
```

### 2.4 Phase 3: identity and merge

| Test | Assertion |
|---|---|
| `test_merge_moves_parent_of_edge` | Child previously under source is under survivor |
| `test_merge_deduplicates_edge` | No duplicate `(subject, object, type)` edge |
| `test_merge_removes_self_loop` | Merging a parent with its child yields no self-edge |
| `test_merge_refuses_second_parent` | A child cannot end with two distinct parents |
| `test_undo_restores_relationships` | After undo, both facilities have their original edges |
| `test_curated_identity_resolves_exact_refs` | Ref resolution uses `facility_source_links`, not names |
| `test_curated_identity_is_idempotent` | Second run resolves to the survivor and is a no-op |
| `test_curated_identity_rejects_missing_ref` | Missing ref fails with `CURATED_REF_NOT_FOUND` |
| `test_curated_identity_rejects_ambiguous_ref` | A ref linked to two facilities fails |
| `test_uplb_parent_merge` | UPLB has one parent after the decision |
| `test_uplb_cas_merge` | Exactly one College of Arts and Sciences remains |
| `test_uplb_cas_keeps_both_osm_refs` | The surviving Wikipedia child carries both OSM CAS refs |

Gate:

```sql
-- one UPLB parent
select count(*) from core.facilities
where display_name in ('University of the Philippines Los Baños',
                       'University of the Philippines-Los Baños')
  and record_status <> 'merged';
-- 1

-- no edge on a tombstone
select count(*) from core.facility_relationships r
join core.facilities s on s.id = r.subject_facility_id
join core.facilities o on o.id = r.object_facility_id
where s.record_status = 'merged' or o.record_status = 'merged';
-- 0
```

### 2.5 Phase 4: campus and UPLB

| Test | Assertion |
|---|---|
| `test_manifest_requires_official_list` | A `linked` manifest without an official list URL fails |
| `test_manifest_rejects_unit_without_ref_or_create` | A unit without refs and without a `create` block fails |
| `test_manifest_rejects_duplicate_ref` | A ref reused across parent and units fails |
| `test_parent_refs_must_resolve_to_one_facility` | Ambiguous parent fails |
| `test_child_refs_must_resolve_to_one_facility` | Ambiguous child fails |
| `test_ref_to_tombstone_fails` | A merged tombstone ref fails `CAMPUS_REF_TOMBSTONE` |
| `test_created_child_has_release_and_source_record` | Fixture-created child has a curated release and source record; no bare `core.facilities` insert |
| `test_created_child_is_idempotent` | A second ingest creates no additional fixture child |
| `test_child_psgc_inherits_from_parent` | New location row with `method='campus_parent_psgc'` |
| `test_parent_psgc_conflict_fails` | A differing parent PSGC fails `CAMPUS_PSGC_CONFLICT` |
| `test_existing_child_psgc_wins` | An existing child PSGC is kept; a differing value records a warning |
| `test_child_without_point_has_no_fabricated_coordinate` | Fixture child has null lat/lon and a warning |
| `test_uplb_has_eleven_children` | The exact 11 official units are linked, including CPAf and the Graduate School |
| `test_uplb_existing_units_linked_not_created` | CPAf and Graduate School resolve by OSM ref; zero created units |
| `test_uplb_has_one_parent` | One non-merged parent carries all 11 children |
| `test_uplb_has_one_cas` | One College of Arts and Sciences remains |
| `test_uplb_cas_is_the_wikipedia_child` | The surviving CAS carries the Wikipedia and both OSM refs |
| `test_uplb_children_have_psgc` | 11/11 children have a PSGC; CPAf keeps `0403411004` |
| `test_reconcile_is_idempotent` | Second reconcile adds no edge, no location, no child |
| `test_uplb_code_seed_retired` | The UPLB code seed writes no parent edges |
| `test_ust_unchanged` | 10 UST children remain |
| `test_coverage_classifies_every_candidate` | No candidate without a class, reason, or evidence |

UPLB acceptance query:

```sql
with parent as (
  select distinct l.facility_id as id
  from source.facility_source_links l
  join core.facilities f on f.id = l.facility_id
  where l.source_entity_id = 'CHED-HEI:4:04129:UNIVERSITY-OF-THE-PHILIPPINES-LOS-BA-OS:52841bb0'
    and f.record_status <> 'merged'
), children as (
  select o.id, o.display_name
  from core.facility_relationships r
  join core.facilities o on o.id = r.object_facility_id
  where r.relationship_type = 'PARENT_OF'
    and r.subject_facility_id = (select id from parent)
)
select
  (select count(*) from parent) as parents,
  (select count(*) from children) as children,
  (select count(*) from children where display_name ilike '%College of Arts and Sciences%') as cas,
  (select count(*) from parent p
   join core.facility_locations l on l.facility_id = p.id and l.is_current
   where l.psgc_code = '0403411012') as parent_with_psgc,
  (select count(*) from children c
   left join core.facility_locations l on l.facility_id = c.id and l.is_current
   where l.psgc_code is not null) as children_with_psgc,
  (select count(*) from children c
   left join core.facility_locations l on l.facility_id = c.id and l.is_current
   where l.latitude is not null) as children_with_point;
-- parents=1, children=11, cas=1, parent_with_psgc=1,
-- children_with_psgc=11, children_with_point=11
```

Expected names (11):

1. College of Agriculture and Food Science
2. College of Arts and Sciences
3. College of Development Communication
4. College of Economics and Management
5. College of Engineering and Agro-Industrial Technology
6. College of Forestry and Natural Resources
7. College of Human Ecology
8. College of Veterinary Medicine
9. School of Environmental Science and Management
10. College of Public Affairs and Development
11. Graduate School

The two pre-existing OSM records keep their source display names (`UPLB College of Public Affairs
and Development`, `UPLB Graduate School`); the list is the official unit list, not a rename
instruction. UPLB creates no child.

Gate evidence (2026-12-03): `campus-ingest.json`, `campus-reconcile.json`,
`campus-reconcile-2.json`, `campus-coverage.json`, `build-manifest.txt`, `build-verify.txt`, and
`just-check.txt` under `var/reports/data-integrity/phase-4/`. The first reconcile created 10
locations and 2 edges; the second created none. The acceptance query returned `1, 11, 1, 1, 11,
11`. Build manifest logical hash `sha256:c2a4814ca8de47c8ab85dfe5512755d01ad1c0c94fff6cd1a92d610ba3270219`
verified; `just check` reported 789 passed.

### 2.6 Phase 5: campus discovery

| Check | Assertion |
|---|---|
| Candidate census | Every candidate has a class and a reason |
| No name-only links | A sample of 30 linked campuses has an official list or a structural second signal |
| No fabricated locations | Created children without a point have null coordinates |
| Top-500 progress | Linked share is reported, not asserted |
| Unresolved list | Every unresolved campus names the missing evidence and an owner; it is a backlog item, not a completed state |
| No silent single-unit | A `single_unit` candidate has an official one-unit list or evidence that no separate unit exists |
| No confirmed multi-facility campus without children | Any exception is `unresolved` with a named blocker and owner |

Gate evidence (2026-12-04): `campus-coverage.json`, `campus-reconcile.json`,
`campus-reconcile-2.json`, `campus-acceptance.txt`, `pytest-campus.txt`, `build-manifest.txt`,
`build-verify.txt`, and `just-check.txt` under `var/reports/data-integrity/phase-5/`. The census has
11,178 candidates: 30 `linked`, 0 `single_unit`, 4,351 `unresolved`, and 6,797 `not_a_campus`; the
top 500 has 30 linked (0.06). The 30 reviewed campuses account for 108 edges across 30 parents,
with a PSGC and point on every child, no child on a tombstone, and no child with two parents. The
30-linked-campus sample passes: every linked manifest has an official list URL, a reviewer, a
reviewed date, and exact refs for each linked unit; incomplete lists name `missing_evidence` (UST
names its seven missing official units). The 4,351 unresolved rows remain the named Phase 6 backlog
and carry an owner and missing-evidence category, not a completion claim.

### 2.7 Phase 6: verification

| Check | Assertion |
|---|---|
| Pilot size | 100 records with two reviewers |
| Agreement | α ≥ 0.80 for categorical fields, or the instrument is revised |
| Calibration | ECE, sensitivity, specificity, abstention reported |
| Weighted estimate | Point estimate, standard error, 95% CI, sample size |
| No LLM ground truth | Every estimate uses human labels or PPI with human labels |
| Reproducibility | Sampling seed and frame hash recorded |

### 2.8 Phase 7: rollout

| Check | Assertion |
|---|---|
| `just check` | Passes |
| `uv run pytest --require-integration` | Passes |
| Clean rebuild | Same logical hash as the reference build |
| Build verify | Exit 0 on the reference manifest |
| Campus gate | UPLB invariants pass |
| Docs | ADR and all touched docs updated |
| Release notes | Coverage, limitations, and unresolved campuses listed |

## 3. Determinism acceptance in detail

A build is deterministic when all of the following hold:

1. The input set is pinned: every source release has a checksum; every curated file has a hash.
2. The stage order is fixed by code, not by dictionary iteration or filesystem order.
3. The facility key is derived from source refs, not UUIDs.
4. The hash stream is sorted and canonicalised.
5. Timestamps and UUIDs are excluded.
6. The same input set run twice produces the same hash.
7. A changed input produces a different hash.
8. A changed code path that changes canonical content produces a different hash.

Test with a fixture and with the real snapshot:

```bash
# Fixture
uv run pytest apps/ingestion/tests/test_build_pipeline.py -q

# Real snapshot (scratch database)
philfacilities-ingest build run --replay-manifest <pinned> --curated data/curated --apply
philfacilities-ingest build manifest --output var/reports/data-integrity/rebuild-1.json
# reset the scratch database, run the same command, then:
philfacilities-ingest build manifest --output var/reports/data-integrity/rebuild-2.json
# compare logical_hash
```

A mismatch is a release blocker. Do not "fix" it by excluding the differing field from the hash
without a documented decision.

## 4. Evidence bundle

Every phase leaves a bundle under `var/reports/data-integrity/phase-<n>/`:

```text
phase-0/
  baseline-counts.txt
  uplb-before.json
  schema-head.txt
  release-manifest.json
phase-1/
  build-manifest-a.json
  build-manifest-b.json
  verify.txt
phase-2/
  curated-validate.txt
  apply-first.json
  apply-second.json
  correction-assertions.csv
phase-3/
  uplb-parent-before.json
  uplb-parent-after.json
  merge-audit.json
  undo-test.txt
phase-4/
  campus-coverage.json
  uplb-after.json
  uplb-children.csv
phase-5/
  candidate-census.csv
  top-500-progress.json
  unresolved.csv
phase-6/
  sample-frame.json
  gold-labels.jsonl
  agreement.json
  calibration.json
  accuracy.json
phase-7/
  clean-rebuild-manifest.json
  build-verify.txt
  test-summary.txt
```

Retention: keep the bundles for the life of the dataset. They are generated and gitignored; the
durable decisions go into the ADR and the focused docs.

## 5. CI gates

Add to CI in Phase 7:

1. `just check`.
2. `uv run pytest --require-integration`.
3. Determinism fixture: build twice, compare hash.
4. Merge invariant: no `PARENT_OF` edge on a tombstone.
5. Campus invariant: UPLB parent/children/CAS counts.
6. Curated validation: `curated validate --path data/curated`.
7. Migration upgrade/downgrade on a scratch database.

A gate that cannot run in CI (for example a full source replay) is a release checklist item, not a
silent omission.

## 6. Definition of done traceability

| README "definition of done" item | Proven by |
|---|---|
| `data/curated/` is the only hand-edited input | `curated validate`; no manual-write path in docs; review checklist |
| Correction survives replay and rebuild | `test_correction_survives_replay`; clean rebuild hash |
| Merge remaps relationships, no orphan/self-loop/duplicate | `test_relationship_merge.py`; SQL invariant |
| UPLB one parent, 11 children, one CAS | `test_campus_uplb.py`; acceptance query |
| `build manifest` and `build verify` exist | Phase 1 gate; clean rebuild |
| Campus coverage is measured | `campus coverage` report; Phase 5 gate |
| Verification pilot with human labels and calibration | Phase 6 gate |
| Docs and ADR updated | Phase 7 docs check |
| `just check` and integration pass | Phase 7 gate |
| Campus and determinism tests are required | CI gates |

## 7. Reviewer sign-off

A reviewer signs off a phase only when:

- the phase gate command output is attached;
- the evidence bundle is present;
- the diff contains no unrelated changes;
- the migration is additive and reversible;
- the docs describe the new behaviour;
- the risk register is updated with anything newly discovered;
- no stop condition from [MASTER_PROMPT.md](MASTER_PROMPT.md) is open.

Sign-off is a role, not a person: `reviewer:role:data-maintainer`. Do not put personal data in the
evidence bundle.
