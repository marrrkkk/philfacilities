# Continuation prompt: finish Phase 5 evidence and handoff

Use this prompt with a fresh agent. Do not repeat completed work. Read
[`AGENTS.md`](../../AGENTS.md) and [`docs/README.md`](../../docs/README.md) first.

## Objective

Finish the PhilFacilities data-integrity Phase 5 program:

1. Every multi-facility campus that was reviewed has its facilities as `PARENT_OF` children, like
   UPLB.
2. All corrections are reproducible through `data/curated/` plus the ingestion pipeline; no
   canonical DB row is hand-edited.
3. Rebuild/replay reproduces the same final data.
4. Tests and docs are updated with code, and commands/test evidence is saved under
   `var/reports/`.

Non-negotiable rules: preserve source values; publish only after a rights decision; keep missing
separate from zero/false; preserve PSGC leading zeros and coordinate precision/method; never
auto-merge ambiguous records; registry presence is not operational status; synthetic data stays
labeled; OpenAPI, `taxonomy.py`, and `rights.py` own their vocabularies.

The working tree is very dirty with pre-existing uncommitted work. Do not commit, reset, or stash
without explicit user instruction. Reports belong in `var/reports/`, not `docs/`.

## Already done — do not redo

- Phase 5 discovery (`apps/ingestion/philfacilities_ingest/domain/campus_discovery.py`) is complete:
  deterministic candidate census, priority scoring, four classes, regional/type aggregates, and
  top-500 linked share.
- `data/curated/campuses/` contains 30 reviewed manifests (UST, UPLB, 23 Batch 1, five Batch 2:
  CMU, VSU, TAU, LSPU San Pablo, UB Batangas). Every unit resolves by exact
  `(agency_code, source_entity_id)` ref; no name-only link.
- Curated identity decisions are applied and idempotent:
  `data/curated/identity/2026-12-03-uplb.jsonl`, `2026-12-03-uplb-units.jsonl`,
  `2026-12-03-ust.jsonl`, `2026-12-04-batch2.jsonl`.
- Applied canonical state: 108 `PARENT_OF` edges, 30 parents, 108 children; every child has a PSGC
  and a point; 0 merged children; 0 children with two parents. Second reconcile created 0 writes.
- Coverage: 11,178 candidates — 30 `linked`, 0 `single_unit`, 4,351 `unresolved`, 6,797
  `not_a_campus`; top-500 linked share 0.06. Every candidate has class, reason, evidence, owner;
  every unresolved row names missing evidence. UST's seven missing official units are named.
- `finalize-data` CLI/production paths apply curated corrections, curated identity, campus
  reconcile, and coverage by default; library callers opt in with paths. `source run --group
  approved` uses the same defaults.
- Discovery precision rules and regression tests are in place: `amenity=school` excluded; shared
  PSGC + 3x3 grid at `NEAR_DEGREES = 0.02`; standalone HEIs are institutions; building/short labels
  are not parents; OSM `building=*` is not a campus parent; `College of Engineering` remains a unit.
- Fixed a real production-path bug: `psgc_fill._projected_payload_sql()` used a bare `text()`
  fragment and raised `NotImplementedError` at `.label("payload")` on a populated registry. It now
  returns `func.jsonb_build_object(...)` from `SourceRecord.raw_payload[key]`. Regression test:
  `test_sql_projection_is_a_labelable_select_expression` in
  `apps/ingestion/tests/test_psgc_fill.py`.
- Fixed `test_campus_uplb.py::test_uplb_and_ust_reconcile_together` to use a temporary manifest
  directory, so the 30 production manifests do not break the synthetic fixture.
- Docs updated with final counts: `.plan/data-integrity/README.md`,
  `.plan/data-integrity/05-acceptance-and-evidence.md`,
  `.plan/data-integrity/04-implementation-plan.md`,
  `.plan/data-integrity/plans/phase-5-campus-discovery.md`,
  `.plan/data-integrity/plans/phase-5-campus-completion.md`, `docs/ingestion.md`,
  `data/curated/README.md`, and `var/reports/data-integrity/phase-5/README.md`.

## Evidence already captured

Under `var/reports/data-integrity/phase-5/`:

- `campus-validate.txt` — 30 manifests, 108 units.
- `campus-ingest.json`, `campus-reconcile.json`, `campus-reconcile-2.json` — applied ingest, 17 new
  edges, then 0 writes.
- `campus-coverage.json`, `coverage-invariants.txt` — 11,178 candidates and invariants.
- `campus-acceptance.txt` — `108 | 30` edges/parents; `108 | 108 | 108 | 0` children/PSGC/point/merged.
- `pytest-campus.txt` — **99 passed** (includes the new PSGC regression).
- `build-manifest.json`, `build-manifest.txt`, `build-verify.txt` — hash
  `sha256:d3e6a1fdaf03605d8e68c54850be24926e5e34b129589abb5ad01ea75d442d7b`; `ok: true`,
  `errors: []`; 248,411 facilities, 108 edges, 30 parents, 35 curated inputs.
- `just-check.txt` — **820 passed**, ruff/format/mypy/eslint/typecheck/frontend build green, 616
  markdown links resolve, import boundaries and repository layout ok, `exit=0`.
- `finalize-campus-dry-run.json`, `finalize-campus-coverage.json` — campus-only finalize path: 30
  manifests, 108 units, 0 created edges, 11,178 candidates.

## Remaining work

1. **Full production `finalize-data --dry-run` is still unverified end to end.** It was attempted
   three times, but each run was killed by an external server restart (the first time it failed at
   `psgc_fill`, which is now fixed; later attempts were killed mid-pass). A bounded execution of the
   real `_linked_payloads` against the production DB succeeded: 100 locations, 100 payload maps,
   1.04 s, projected keys including `psgc_code` and `tags`. `just check` and the targeted suite are
   green. Do not claim the full dry run passed until it actually completes.
   - To finish it despite restarts, run it in a detached Docker container (containers survive the
     restarts while shell and systemd user processes do not). This was already smoke-tested:
     ```bash
     docker run --rm --network host \
       -v /home/mark/code/projects/philfacilities:/app \
       -v /home/mark/.local/share/uv/python/cpython-3.14-linux-x86_64-gnu:/home/mark/.local/share/uv/python/cpython-3.14-linux-x86_64-gnu \
       -w /app python:3.14-slim /app/.venv/bin/python -c 'import psycopg; print("ok")'
     ```
     Start the run detached, e.g.:
     ```bash
     docker run -d --name pf-finalize --network host \
       -v /home/mark/code/projects/philfacilities:/app \
       -v /home/mark/.local/share/uv/python/cpython-3.14-linux-x86_64-gnu:/home/mark/.local/share/uv/python/cpython-3.14-linux-x86_64-gnu \
       -w /app python:3.14-slim /app/.venv/bin/python /app/.venv/bin/philfacilities-ingest \
       finalize-data --dry-run \
       --coverage-output var/reports/data-integrity/phase-5/finalize-dry-run-coverage.json \
       > var/reports/data-integrity/phase-5/finalize-dry-run.json 2>&1
     ```
     Note: redirecting a detached container's stdout on the host does not capture container logs;
     prefer `docker logs pf-finalize` and then write the parsed result to the report file.
   - When it finishes, parse the JSON, confirm all passes are `ok` and `campus_coverage` reports
     11,178 candidates, then update the gate table in
     `var/reports/data-integrity/phase-5/README.md` from "campus dry run" to "full dry run" and add
     `finalize-dry-run.json` / `finalize-dry-run-coverage.json` to the file list.
   - Do **not** run `finalize-data --apply` on the 248k-record DB without explicit user approval;
     it would rewrite unrelated canonical state. Dry-run plus idempotent reconcile is the evidence
     for this phase.

2. Update the stale `819 passed` line to `820 passed` in:
   - `.plan/data-integrity/plans/phase-5-campus-discovery.md` (completion evidence table)
   - `var/reports/data-integrity/phase-5/README.md` (gate table)

3. Re-run `build verify` after any further code change; the current hash and verify result are
   already saved and should remain unchanged because the PSGC fix only changes SQL construction.

4. Optional Phase 6 backlog, only if the user asks: unresolved manifests for MMSU, UP Manila,
   Ateneo, ISPC, UE, RC Al-Khwarizmi, NVSU and TSU relation; reviewed `not_a_campus` exclusion
   manifests. Do not silently convert them to linked campuses.

## Continuation result (2026-12-09)

Supersedes "Remaining work" items 1–3 below where they conflict:

1. Full `finalize-data --dry-run` was run in pass groups on the production DB
   (`var/reports/data-integrity/phase-5/finalize-dry-run-summary.json` + groups log): geography,
   cleanup, and curated/campus groups exit 0; campus reconcile creates nothing and coverage is
   11,178 candidates. The identity group did **not** complete — whole-table loads reached
   5.4 GB RSS + 2.8 GB swap on this 6 GB host and the worker was killed after ~42 min. Do not
   claim the monolithic dry run passed; rerun on a larger host. `finalize-data --apply` was not
   run.
2. The stale `819 passed` lines were already `820 passed`; current full-suite count is
   830 passed + 2 native-extension environment failures in the slim container
   (`var/reports/data-integrity/phase-7/pytest-full.txt`).
3. `build verify` re-run 2026-12-09: `ok: true`, hash `sha256:d3e6a1fd…` unchanged. This run
   also backfilled, through the pipeline only (`curated apply --only corrections --apply`, a
   no-op replay), the missing provenance link behind the one P8 census violation, and drew the
   Phase 6 pilot sample. See `var/reports/data-integrity/phase-6/README.md` and
   `phase-7/README.md`. The pilot was then labeled 2026-12-10 under a user-authorized
   agent-labeling override (two blind agent passes + browser-evidence adjudication, not human
   gold): facility_type accuracy 0.962, α missed 0.80 on facility_type/ownership (instrument
   revised), calibration triage_only everywhere — see `phase-6/README.md`. Human gold labels
   and the clean-rebuild proof remain pending.

## Verification commands

```bash
uv run pytest apps/ingestion/tests/test_campus_discovery.py \
  apps/ingestion/tests/test_campus_manifest.py \
  apps/ingestion/tests/test_campus_uplb.py \
  apps/ingestion/tests/test_wikipedia_campus.py \
  apps/ingestion/tests/test_finalize.py \
  apps/ingestion/tests/test_curated_corrections.py \
  apps/ingestion/tests/test_curated_identity.py \
  apps/ingestion/tests/test_psgc_fill.py -q --require-integration

uv run philfacilities-ingest campus validate --path data/curated/campuses
uv run philfacilities-ingest campus reconcile --path data/curated/campuses --apply   # must be no-op
uv run philfacilities-ingest build verify --manifest \
  var/reports/data-integrity/phase-5/build-manifest.json
just check
```

Start the test DB if integration tests cannot connect:

```bash
docker compose -f infra/compose.yaml --profile test up -d test-db
```

## Definition of done for this continuation

- No canonical row was edited by hand; every fix is in `data/curated/` or code.
- 30 linked campuses / 108 `PARENT_OF` edges / 108 children with PSGC and point still hold.
- Full `finalize-data --dry-run` completes and is recorded, or the environment blocker is stated
  explicitly with the bounded production evidence already captured.
- Docs and evidence agree on 30 linked, 108 edges, 11,178 candidates, 4,351 unresolved, 6,797
  not-a-campus, top-500 share 0.06, 99 targeted tests, 820 full-suite tests.
- `build verify` remains `ok: true`; `just check` remains green.
