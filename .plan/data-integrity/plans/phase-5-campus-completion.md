# Phase 5 completion: every multi-facility campus linked through curated data

> **Status**: Complete 2026-12-04. The 30-reviewed-campus gate is met: 30 manifests, 108
> `PARENT_OF` edges, 108 children with PSGC and point. The 4,351 unresolved candidates remain the
> named Phase 6 backlog, not a hidden completion.
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §8.
> **Acceptance**: [../05-acceptance-and-evidence.md](../05-acceptance-and-evidence.md) §2.6.

## Goal

Every published campus that the registry can show to have more than one facility has those
facilities as `PARENT_OF` children, linked by a reviewed manifest under `data/curated/campuses/`.
Every other candidate stays in the census with a class, a reason, missing evidence, and an owner.
No canonical row is edited by hand, and a clean rebuild plus the same curated inputs reproduces the
same hierarchy.

The target is not "link every school". It is:

1. **Linked**: the official unit list or a reviewed structural signal names at least two units, and
   every unit resolves to an exact source ref.
2. **Single unit**: the official list has one degree-granting unit, or the evidence shows no
   separate units. This is a reviewed decision, never a default.
3. **Unresolved**: a real campus whose unit list or exact refs are still missing. It names the
   blocker and the owner. It is a backlog item, not a hidden completion.
4. **Not a campus**: a building, office, department, clinic, or duplicate feature that cannot be a
   campus parent. It is excluded by a reviewed rule or a reviewed exclusion, not by a name guess.

## Final state

The 2026-12-04 census after the reviewed batches has **11,178 candidates**:

| Class | Count | Meaning |
|---|---:|---|
| `linked` | 30 | Reviewed manifest; 108 children in total |
| `single_unit` | 0 | None reviewed yet |
| `unresolved` | 4,351 | Real queue; many are branch campuses or single-site schools |
| `not_a_campus` | 6,797 | Buildings, offices, units, and institutions without a campus signal |

The Phase 5 gate's 30-linked-campus sample is met. Batch 1 linked 23 campuses, Batch 2 linked five
(CMU, VSU, TAU, LSPU San Pablo, UB Batangas), and UST/UPLB complete the 30. The remaining 4,351
unresolved rows are the measured Phase 6 backlog: each names an owner and the missing evidence, and
none is relabeled to make the count look complete. The 30 linked campuses are the reviewed slice,
not a claim that the whole long tail is done. The verification program's ≥80% top-500 linked-share
target is not claimed here: the measured share is 0.06 and remains a Phase 6/7 target.

## Workstreams

### A. Discovery precision (code + tests)

The census must stop promoting the wrong parents before the review batch starts.

- [x] `amenity=school` is not a campus signal; only `university`/`college`.
- [x] Same-area discovery requires a shared PSGC and a 3x3 grid at `NEAR_DEGREES = 0.02`.
- [x] Acronym suffix must start with an academic-unit phrase.
- [x] A named institution followed by a unit is a unit; a standalone institution is not.
- [x] Buildings and landmarks are never campus parents.
- [x] A standalone HEI such as `College of Saint Catherine` or `College of Divine Wisdom` is an
      institution, not an academic-unit orphan. Rule: a CHED-HEI ref, or a saint/religious
      institution name, wins over the bare `College of ...` pattern.
- [x] Building/unit tokens `classroom`, `bldg`, `guard house`, `clinic`, `administration`,
      `research & development` are building-like, not campus parents.
- [x] A single short token (`Farmi`, `Isrds`, `Cpadm`, `Admin`) is a building/unit label, not a
      campus parent, unless it already has children or a manifest.
- [x] Add regression tests for each new rule.

### B. Identity cleanup (curated merges, no hand edits)

Duplicate OSM features hide the real parent and split the unit list. Merge only when the exact
refs, coordinates, and official identity agree.

- [x] UPLB: merge the seven remaining `UPLB College of ...` OSM duplicates into the Wikipedia
      units already linked by the UPLB manifest (CAFS, CDC, CEM, CEAT, CFNR, CHE, CVM). CAS is
      already merged.
- [x] Central Mindanao University: merge the `Farmi` and `Isrds` OSM features into the CMU parent,
      or exclude them if they are buildings, so the CMU colleges attach to CMU.
- [x] Visayas State University: merge the CHED main record and the OSM campus feature(s) into one
      parent before linking units.
- [ ] Nueva Vizcaya State University: merge the CHED main/Bambang records and the OSM campus
      feature into the correct parent. **Backlog**: still unresolved in the census.
- [x] Tarlac Agricultural University: merge the CHED record and the OSM campus feature; keep the
      TAU buildings as units, not parents.
- [x] Laguna State Polytechnic University: merge each CHED campus record with its OSM campus
      feature before linking units.
- [ ] UP Manila: decide whether the two OSM features are one campus (Joaquin Gonzales Compound +
      Padre Faura campus) or two; if one, merge and correct the PSGC. Do not link the School of
      Health Sciences branches in Baler, Tarlac, Koronadal, or Leyte. **Backlog**.
- [ ] Ateneo: keep the Quezon City and Makati campuses separate. Merge each OSM feature into the
      matching CHED record; do not treat the School of Medicine (Pasig) or the Graduate School of
      Business (Makati) as children of the QC campus. **Backlog**.
- [ ] UE: keep Manila and Caloocan separate. Merge each OSM feature into the matching CHED record.
      **Backlog**: the UE campus remains unresolved, not linked by a name match.
- [ ] TSU: the `relation/7908772` feature is a single `building=yes` multipolygon tagged as the
      main campus. Treat it as a building/unit of TSU, not a second campus parent. **Backlog**:
      TSU Main is linked through `tsu-main`; the relation stays unresolved rather than becoming a
      second parent.

### C. Reviewed manifest batch

Each manifest names the parent, every unit by exact ref, the official list, the reviewer, and the
gap. An incomplete official list is allowed when it names `missing_evidence`; a linked manifest
with fewer than two units needs a `single_unit_reason`.

#### Batch 1: existing OSM units, clean parents

| # | Campus | Candidate key | PSGC | Units | Official list |
|---:|---|---|---|---:|---|
| 1 | University of Santo Tomas | `manifest:ust` | `1380606076` | 14 | ust.edu.ph (done) |
| 2 | University of the Philippines Los Baños | `manifest:uplb` | `0403411012` | 11 | uplb.edu.ph/college (done) |
| 3 | Cagayan State University - Andrew's Campus | `facility:osm:osm:way/864639525` | `0201529034` | 6 | csu.edu.ph |
| 4 | Tarlac State University Main Campus | `facility:osm:osm:way/106874628` | `0306916041` | 6 | tsu.edu.ph/academics/colleges |
| 5 | University of Antique | `facility:osm:osm:way/273623145` | `0600616004` | 5 | antiquespride.edu.ph/campuses |
| 6 | Nueva Ecija University of Science and Technology - Main Campus | `facility:osm:osm:way/120108977` | `0304903095` | 4 | neust.edu.ph |
| 7 | Isabela State University Ilagan Campus | `facility:osm:osm:way/153010967` | `0203114067` | 4 | isu.edu.ph |
| 8 | Catanduanes State University | `facility:osm:osm:way/237765548` | `0502011015` | 5 | catsu.edu.ph/programs |
| 9 | University of Southern Mindanao-Kidapawan City Campus | `facility:osm:osm:way/1370789433` | `1204704021` | 3 | usm.edu.ph |
| 10 | Isabela State University - Main Campus | `facility:osm:osm:way/426512735` | `0203112012` | 3 | isu.edu.ph |
| 11 | Benguet State University | `facility:osm:osm:relation/7917266` | `1401110012` | 3 | bsu.edu.ph |
| 12 | University of the Assumption | `facility:osm:osm:way/116692362` | `0305416027` | 3 | ua.edu.ph |
| 13 | Mindanao State University - Naawan | `facility:osm:osm:way/1423787929` | `1004318010` | 3 | msunaawan.edu.ph |
| 14 | Jose Rizal Memorial State University-Katipunan | `facility:osm:osm:relation/18451367` | `0907203016` | 3 | jrmsu.edu.ph |
| 15 | Romblon State University | `facility:osm:osm:relation/16034416` | `1705909010` | 2 | rsu.edu.ph |
| 16 | Southern Luzon State University | `facility:osm:osm:way/110352288` | `0405623020` | 2 | slsu.edu.ph |
| 17 | Batangas State University | `facility:osm:osm:way/129493352` | `0401005014` | 2 | batstate-u.edu.ph |
| 18 | La Salette University | `facility:osm:osm:way/166903609` | `0203135017` | 2 | lasalette.edu.ph |
| 19 | Davao Oriental State University | `facility:osm:osm:way/169926966` | `1102509007` | 2 | dorsu.edu.ph |
| 20 | The College of Maasin | `facility:osm:osm:way/266073283` | `0806407050` | 2 | cm.edu.ph |
| 21 | University of the East (Manila) | `facility:osm:osm:way/71236251` | null | 2 | ue.edu.ph |
| 22 | Central Luzon State University | `facility:osm:osm:way/794431227` | `0304917040` | 2 | clsu.edu.ph |
| 23 | Southern Christian College | `facility:osm:osm:way/655564864` | `1204709024` | 2 | southernchristiancollege.edu.ph |
| 24 | RC Al-Khwarizmi International College Foundation, Inc. | `facility:osm:osm:node/4420042592` | `1903617060` | 2 | rcakic.edu.ph |
| 25 | UEP - Asian Development Foundation College | `facility:osm:osm:node/7385377493` | `0804805059` | 2 | uep.edu.ph |
| 26 | President Ramon Magsaysay State University - San Marcelino Campus | `facility:osm:osm:way/426308091` | `0307111020` | 2 | prmsu.edu.ph |
| 27 | Bicol University West Campus | `facility:osm:osm:way/71436545` | `0500503034` | 2 | bicol-u.edu.ph |

Linked: 23 of the 25 new Batch 1 candidates (items 3–27); UST and UPLB were already linked. The
University of the East (Manila) and RC Al-Khwarizmi International College Foundation have no
reviewed manifest in this batch; both remain `unresolved` with their missing evidence, not linked by
a name guess.

#### Batch 2: parent merge required first

| # | Campus | Candidate key | Blocker | Official list |
|---:|---|---|---|---|
| 28 | Central Mindanao University | `facility:osm:osm:relation/19260703` | `Farmi`/`Isrds` duplicates; CHED/DepEd duplicates | cmu.edu.ph |
| 29 | Visayas State University | `facility:osm:osm:relation/1289432` | CHED/OSM parent duplicates | vsu.edu.ph |
| 30 | Nueva Vizcaya State University | `facility:osm:osm:way/241144968` | CHED main/Bambang and OSM duplicates | nvsu.edu.ph |
| 31 | Tarlac Agricultural University | `facility:osm:osm:relation/16755336` | CHED/OSM duplicates; buildings are units | tau.edu.ph |
| 32 | Laguna State Polytechnic University - San Pablo City Campus | `facility:osm:osm:way/100127597` | CHED/DepEd duplicates | lspu.edu.ph |

Linked: CMU, VSU, TAU, and LSPU San Pablo. University of Batangas was added to this batch as a
fifth parent merge. NVSU remains `unresolved`: the CHED/Bambang and OSM records are still not
resolved to one parent, so no manifest writes an edge.

### D. Unresolved manifests for branch-campus collisions

These are real institutions, but the name-prefix units are separate campuses or schools. The
manifest records the official list and the missing evidence, and links nothing. None was required
for the 30-campus gate; they remain Phase 6 backlog items and stay `unresolved` in the census.

- [ ] Mariano Marcos State University — CHED satellite campuses in Dingras, Currimao, and Laoag.
- [ ] University of the Philippines Manila — School of Health Sciences branches in Baler, Tarlac,
      Koronadal, and Leyte.
- [ ] Ateneo de Manila University — QC, Makati (Graduate School of Business), and Pasig (School of
      Medicine and Public Health) are separate campuses.
- [ ] Ilocos Sur Polytechnic State College — Tagudin, Santiago, and Narvacan are separate campuses.
- [ ] Cagayan State University system — Andrews is linked; the other campuses stay separate.

### E. Reviewed exclusions (`not_a_campus`)

A campus manifest cannot yet express "this candidate is not a campus". Add `status:
"not_a_campus"` to the manifest schema, or an equivalent reviewed exclusion file, so the census
can carry the decision instead of re-deriving it from a name. None was required for the 30-campus
gate; discovery rules already classify these rows as `not_a_campus` or `unresolved`, and the
reviewed-exclusion file remains a Phase 6 improvement.

- [ ] `Farmi`, `Isrds` — CMU buildings/units, not parents (merge or exclude).
- [ ] `CBAA-Accountacy Department` — department, not a campus.
- [ ] `Veterinary Medicine Clinic` — clinic, not a campus.
- [ ] `TAU - Research & Development`, `TAU Administration Bldg.`, `TAU - College of Engineering &
      Technology Annex II Bldg.` — buildings.
- [ ] `SB Classroom`, `CSU Guard House`, `University Clinic`, `Cpadm`, `Admin` — buildings.
- [ ] `Collge of Home Sciences and Industry` — unit of CLSU.
- [ ] `CLSU Distance, Open, and Transnational University` — unit of CLSU.
- [ ] `AMA CLC` — learning center, not a campus.
- [ ] `Colleges of Advance Technology and Management of the Phils.` — its suspected units are CRT
      branches, not its own.
- [ ] `Bicol University Development Foundation Inc.` — foundation, not the university campus.
- [ ] `Jesse M. Robredo Institute of Governance and Development`, `Open University` — Bicol
      University units.
- [ ] `Forestry Annex`, `I.T. One Stop Shop`, `DA-BAR Network Headquarters`, `Crop Production
      Department`, `Grade School Dept. St. Mary's University` — units/buildings.
- [ ] `SJDM Cornerstone College Inc.` — its suspected unit is a different institution.

### F. Pipeline and reproducibility

- [x] Finalize applies curated corrections, curated identity, campus reconcile, and coverage by
      default in CLI/production paths; library callers opt in.
- [x] Campus reconcile is idempotent and inherits the parent PSGC.
- [x] UST and UPLB code seeds are retired; manifests are the only relationship source.
- [x] Every new manifest is applied through `campus ingest` + `campus reconcile`, never SQL.
- [x] Every identity merge is a `data/curated/identity/*.jsonl` decision, never a name match.
- [x] A second reconcile creates no edge, location, or child.
- [x] `finalize-data` applies the same curated inputs and reconciles after fusion, so the final
      state is reproducible from the repository, not from a one-off database edit.
- [x] Coverage is regenerated after each batch; the counts in the docs and evidence are updated.

### G. Verification and evidence

Commands:

```bash
uv run philfacilities-ingest campus validate --path data/curated/campuses
uv run philfacilities-ingest campus ingest --path data/curated/campuses --apply
uv run philfacilities-ingest campus reconcile --path data/curated/campuses --apply
uv run philfacilities-ingest campus reconcile --path data/curated/campuses --apply   # no-op
uv run philfacilities-ingest campus coverage --output var/reports/data-integrity/phase-5/campus-coverage.json
uv run pytest apps/ingestion/tests/test_campus_discovery.py apps/ingestion/tests/test_campus_manifest.py apps/ingestion/tests/test_campus_uplb.py -q --require-integration
just check
```

Evidence to save under `var/reports/data-integrity/phase-5/`:

- `campus-validate.txt`
- `campus-ingest.json`
- `campus-reconcile.json`
- `campus-reconcile-2.json` (must show no writes)
- `campus-coverage.json`
- `campus-coverage-summary.txt`
- `coverage-invariants.txt`
- `campus-acceptance.txt`: parent count, child count, children with PSGC, children with point,
  edge-on-tombstone count
- `finalize-dry-run.json`, `finalize-dry-run-coverage.json`: the production finalize path
- `pytest-campus.txt`
- `build-manifest.txt`, `build-verify.txt`
- `just-check.txt`

## Acceptance criteria

1. [x] The 30-linked-campus sample is complete: each linked manifest has an official list URL, exact
   refs for every unit, a reviewer, and a reviewed date.
2. [x] No linked campus has a name-only link, a fabricated coordinate, or a child on a tombstone.
3. [x] Every child has a PSGC (inherited or existing) and a point where the source has one.
4. [x] Every unresolved candidate has a class, reason, missing evidence, and owner.
5. [x] Every `not_a_campus` exclusion names the discovery rule or reviewed decision that classified
   it.
6. [x] The second reconcile is a no-op.
7. [x] `campus validate`, the targeted tests, and `just check` pass.
8. [x] The coverage counts in `README.md`, the Phase 5 plan, and the acceptance doc match the
   generated report.
9. [x] No SQL was used to create or repair a canonical row; the hierarchy comes from curated
   manifests and identity decisions.
10. [ ] The full clean-rebuild proof is Phase 7's exit gate, not this batch's; Phase 5 records the
    repository inputs, the idempotent replay, and `build verify` as the evidence that the rebuild
    will reproduce them.

## Risks and controls

| Risk | Control |
|---|---|
| Linking a branch campus as a child of a main campus | Name-prefix groups are reviewed; a branch campus becomes an `unresolved` manifest or stays separate |
| Duplicate OSM features split the unit list | Exact-ref identity merge with coordinates and official identity; no name-only merge |
| A building becomes a parent | Building/unit rules plus reviewed exclusions; parent eligibility requires an institution or existing children |
| Incomplete official list looks complete | `complete: false` and named `missing_evidence`; UST is the model |
| Manifest drift after replay | `campus validate` + second reconcile no-op + build verify |
| Review throughput | Batch by region and unit count; one manifest per campus; generate the skeleton from the census, then review every ref |

## Working order

1. [x] Land the discovery-precision rules and tests (workstream A).
2. [x] Land the UPLB duplicate-unit identity decisions and replay them (workstream B, first item).
3. [x] Build and validate Batch 1 manifests (workstream C, items 3–27, except UE and RC
   Al-Khwarizmi).
4. [x] Run ingest, reconcile twice, coverage, and the acceptance query.
5. [x] Add Batch 2 after the parent merges (workstream B/C); NVSU stays unresolved.
6. [ ] Add the remaining unresolved manifests and reviewed exclusions (workstreams D/E). This is
   Phase 6 backlog; it is not required for the 30-campus gate and is recorded honestly here.
7. [x] Update the Phase 5 README, acceptance doc, and coverage evidence with final counts.
8. [x] Run `just check` and the integration suite; save evidence.
