# Phase 0: baseline and guardrails

> **Status**: Not started.
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §3.
> **Rule**: this phase changes no application code and no schema.

## Goal

Freeze the starting point so every later claim can be compared with a reproducible before-state.

## Preconditions

- The repository is at `/home/mark/code/projects/philfacilities`.
- The local database is reachable (`docker exec philfacilities-db-1 psql ...`).
- The user has agreed to checkpoint the dirty tree. If not, stop.

## Steps

### 1. Inspect the tree

```bash
git status --porcelain=v1
git log -1 --oneline
```

Record the output. If there are uncommitted changes unrelated to this plan, do not stage, reset, or
checkout them. Ask the user how to proceed.

### 2. Record the schema head

```bash
ls apps/api/migrations/versions | sort | tail -5
grep -RIn "revision = " apps/api/migrations/versions/0043_location_current_psgc.py
```

Write `var/reports/data-integrity/phase-0/schema-head.txt`.

### 3. Save the baseline counts

Run the queries in [../01-baseline.md](../01-baseline.md) §5 and write:

```text
var/reports/data-integrity/baseline-counts-2026-12-03.txt
```

### 4. Save the UPLB before-state

Save a JSON document with:

- both parent records and their refs;
- all 9 linked children and their refs;
- all three College of Arts and Sciences records and their refs (Wikipedia child plus both OSM
  duplicates);
- the two unlinked official units, CPAf (`osm:relation/10758935`) and Graduate School
  (`osm:way/37331969`), with their current locations and PSGC codes;
- current locations and PSGC codes for parents and linked children;
- the 19 `PARENT_OF` edges.

Write `var/reports/data-integrity/phase-0/uplb-before.json`.

### 5. Save the release manifest

```bash
philfacilities-ingest release-manifest -o var/reports/data-integrity/phase-0/release-manifest.json
```

This pins the source releases and checksums that the snapshot was built from.

### 6. Write the phase note

`var/reports/data-integrity/phase-0/README.md`:

- date, commit, schema head;
- counts and where they were saved;
- the dirty-tree decision;
- anything surprising (for example a missing source release).

## Gate

- baseline file exists and is reproducible;
- UPLB before-state exists and contains the two parents, all three CAS records, and the two
  unlinked units;
- schema head and release manifest are saved;
- no application code or schema changed;
- the user approved the checkpoint.

## Stop conditions

- The database is unreachable.
- The working tree contains uncommitted work that would be overwritten.
- A source release named by the manifest is missing.
- The UPLB records do not match [../01-baseline.md](../01-baseline.md); investigate before
  proceeding.

## Handoff

Give Phase 1:

- the baseline counts;
- the schema head;
- the release manifest;
- the UPLB before-state;
- the dirty-tree decision.
