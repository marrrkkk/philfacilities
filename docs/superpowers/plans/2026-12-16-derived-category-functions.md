# Derived Category Functions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Candidates with no recorded functions gain one derived primary-function row from their category at ingest, so schools show `EDUCATION` instead of no function.

**Architecture:** Add `CATEGORY_PRIMARY_FUNCTIONS` to the taxonomy (single vocabulary source). In `_apply_facility_functions`, when `candidate.functions` is empty and the candidate's `facility_type` is in the map, synthesize one `FunctionData` with `designation_status="unknown"` and `evidence={"derived_from": "facility_type=<type>"}` and run it through the existing insert/assertion loop. No API/web change.

**Tech Stack:** Python 3.12+, SQLAlchemy, pytest (integration tests need the `_test` database).

**Spec:** `docs/superpowers/specs/2026-12-16-derived-category-functions-design.md`

## Global Constraints

- Preserve source values: derived rows must carry `designation_status` = `DESIGNATION_STATUS_UNKNOWN`, never `source_listed`.
- Missing stays missing for ambiguous categories; only the nine mapped categories in the spec derive.
- Do not update the taxonomy version or any API/OpenAPI shape.

## Review Focus

- A candidate that already carries functions (e.g. CHED `EDUCATION` with its own evidence) must not gain a second derived row.
- An ambiguous category (`government_office`, `transport_facility`, `other_qualifying_facility`, …) must gain no row.
- Replaying the same release must not duplicate the derived row (existing per-source-record check).
- A facility matched from a second source with no functions gets its own derived row tied to that source record; summary dedupes by code.
- Native-row candidates (`CandidateBatch`) materialize `functions=[]`, so derivation must key off the candidate, not adapter output.

---

### Task 1: Taxonomy map + derived function at apply time

**Files:**
- Modify: `packages/core/philfacilities_core/domain/taxonomy.py` (after `FUNCTION_CODES`, ~line 590)
- Modify: `apps/ingestion/philfacilities_ingest/pipeline/canonical_profiles.py:46-58` (`_apply_facility_functions`)
- Test: `tests/test_inclusion_model.py` (unit), `tests/test_inclusion_pipeline.py` (integration)
- Modify docs: `docs/data-dictionary.md` (`functions` row, line 52)

**Interfaces:**
- Produces: `CATEGORY_PRIMARY_FUNCTIONS: Final[dict[str, str]]` in taxonomy, keys = category constants, values = function-code strings from `FUNCTION_CODES`.
- Consumes: `DESIGNATION_STATUS_UNKNOWN` from taxonomy; `FunctionData` from `philfacilities_ingest.contracts`.

- [ ] **Step 1: Write failing tests**

Unit (`tests/test_inclusion_model.py`): assert the nine spec mappings exist, `school → EDUCATION`, `health_facility → HEALTHCARE`, ambiguous categories absent, every value in `FUNCTION_CODES`.

Integration (`tests/test_inclusion_pipeline.py`, reusing `_StaticAdapter`/`_candidate`): ingest a `school` candidate with `functions=[]`; assert a `FacilityFunction` row `EDUCATION` exists with `designation_status="unknown"`. Ingest a `government_office` candidate with no functions; assert no function rows. Ingest a `school` candidate carrying an explicit `FunctionData(function_code="TRAINING", ...)`; assert exactly that one row and no derived `EDUCATION`.

- [ ] **Step 2: Run tests to verify failure**

Run: `uv run pytest tests/test_inclusion_model.py -k primary_function -q` and the new integration test.
Expected: FAIL (map missing / no derived row).

- [ ] **Step 3: Implement**

In `taxonomy.py`, after `FUNCTION_CODES`:
```python
CATEGORY_PRIMARY_FUNCTIONS: Final[dict[str, str]] = {
    SCHOOL: "EDUCATION",
    HEALTH_FACILITY: "HEALTHCARE",
    LIBRARY: "PUBLIC_LIBRARY",
    MUSEUM: "MUSEUM",
    SOCIAL_WELFARE_FACILITY: "SOCIAL_WELFARE",
    ENVIRONMENTAL_MONITORING: "ENVIRONMENTAL_MONITORING",
    PUBLIC_SPACE: "PUBLIC_SPACE",
    HOUSING_SERVICE: "HOUSING_SERVICE",
    JUSTICE_FACILITY: "JUSTICE_SERVICE",
}
```
In `_apply_facility_functions`, before the loop:
```python
functions = candidate.functions
if not functions:
    primary = CATEGORY_PRIMARY_FUNCTIONS.get(candidate.facility_type)
    if primary is not None:
        functions = [
            FunctionData(
                function_code=primary,
                designation_status=DESIGNATION_STATUS_UNKNOWN,
                evidence={"derived_from": f"facility_type={candidate.facility_type}"},
            )
        ]
```
then loop over `functions` as today. `source_value` stays `None`, so the assertion raw value is the code itself.

- [ ] **Step 4: Run tests to verify pass**

Run: `uv run pytest tests/test_inclusion_model.py tests/test_inclusion_pipeline.py -q` (integration leg needs the `_test` DB), plus `uv run ruff check .` on touched files.
Expected: PASS.

- [ ] **Step 5: Docs**

`docs/data-dictionary.md` `functions` row: append that a category-derived primary function may be present with designation `unknown` when the source recorded none.

- [ ] **Step 6: Commit**

```bash
git add packages/core/philfacilities_core/domain/taxonomy.py apps/ingestion/philfacilities_ingest/pipeline/canonical_profiles.py tests/test_inclusion_model.py tests/test_inclusion_pipeline.py docs/data-dictionary.md docs/superpowers/specs/2026-12-16-derived-category-functions-design.md docs/superpowers/plans/2026-12-16-derived-category-functions.md
git commit -m "feat(ingest): derive primary function from category when source records none"
```
