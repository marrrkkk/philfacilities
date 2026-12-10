"""Mirror guard: DB model constraints/defaults vs. taxonomy vocabularies.

Checked here (pure import inspection, no DB):

* ``CheckConstraint`` ``IN (...)`` value sets on the models must equal the
  taxonomy tuples for ``inclusion_class``, ``facility_kind``,
  ``relationship_type``, ``authority_level``, ``facility_type``,
  ``ownership_type``, ``operator_type``, ``record_status``,
  ``function_code`` (migration 0045, after a zero-violation national audit),
  ``coverage_scope`` (0046, legacy NATIONAL admitted) and
  ``facility_subtype`` (0047, after hybrid remap of 52 legacy values).
* Column defaults that are taxonomy values must be members of the taxonomy.
* ``FUNCTION_CODES`` shape, and every literal ``function_code`` used by the
  ingestion adapters (AST scan) must be a member, modulo the pinned drift.

``facility_subtype`` is constrained since migration 0047, which first
remapped the 52 legacy DB values outside the union (case variants,
provider-role dumps, project-status values, junk) onto canonical subtypes
per the hybrid reconciliation approved 2026-12-10. There is no
``role_type`` database column.

Resolved drift (2026-12-10): taxonomy grew ``SOURCE_AUTHORITY_CURATED``
(matching migration 0044 + fusion ``AUTHORITY_WEIGHTS``), and adapter
``function_code`` literals were aligned into ``FUNCTION_CODES``.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from philfacilities_core.db.models import Base, Facility
from philfacilities_core.domain.taxonomy import (
    FACILITY_CATEGORIES,
    FACILITY_KINDS,
    FUNCTION_CODES,
    INCLUSION_CLASSES,
    LOCATION_PRECISIONS,
    OPERATOR_TYPES,
    OWNERSHIP_TYPES,
    RECORD_STATUSES,
    RELATIONSHIP_TYPES,
    SOURCE_AUTHORITY_LEVELS,
)
from sqlalchemy import CheckConstraint

REPO_ROOT = Path(__file__).resolve().parents[3]
INGEST_SRC = REPO_ROOT / "apps" / "ingestion" / "philfacilities_ingest"

_IN_RE = re.compile(r"(\w+)\s+IN\s*\(([^)]*)\)")
_CODE_RE = re.compile(r"^[A-Z_]+$")

# Adapter literals (file, value) not in FUNCTION_CODES. Empty since 2026-12-10:
# CORRECTIONAL_CUSTODY/RAIL_TRANSPORT/PUBLIC_LAND_HOLDING were added to taxonomy,
# and nha_wfs HOUSING was aligned to HOUSING_SERVICE. New drift fails the test.
EXPECTED_FUNCTION_CODE_DRIFT: set[tuple[str, str]] = set()


def _constrained_values() -> dict[tuple[str, str], set[str]]:
    """Map (table, column) -> value set for every ``IN (...)`` check."""
    result: dict[tuple[str, str], set[str]] = {}
    for table in Base.metadata.tables.values():
        for constraint in table.constraints:
            if not isinstance(constraint, CheckConstraint):
                continue
            match = _IN_RE.search(str(constraint.sqltext))
            if not match:
                continue
            values = {
                part.strip().strip("'\"") for part in match.group(2).split(",") if part.strip()
            }
            result[(table.name, match.group(1))] = values
    return result


def _column_default(column_name: str) -> object:
    column = Facility.__table__.c[column_name]
    return column.default.arg if column.default is not None else None


def test_inclusion_class_constraint_matches_taxonomy() -> None:
    assert _constrained_values()[("facilities", "inclusion_class")] == set(INCLUSION_CLASSES)


def test_facility_kind_constraint_matches_taxonomy() -> None:
    assert _constrained_values()[("facilities", "facility_kind")] == set(FACILITY_KINDS)


def test_relationship_type_constraint_matches_taxonomy() -> None:
    constrained = _constrained_values()[("facility_relationships", "relationship_type")]
    assert constrained == set(RELATIONSHIP_TYPES)


def test_authority_level_constraint_matches_taxonomy() -> None:
    constrained = _constrained_values()[("datasets", "authority_level")]
    assert constrained == set(SOURCE_AUTHORITY_LEVELS)


def test_taxonomy_columns_without_constraints_stay_unconstrained() -> None:
    constrained = _constrained_values()
    facility_columns = {column for (table, column) in constrained if table == "facilities"}
    assert facility_columns == {
        "facility_kind",
        "facility_type",
        "inclusion_class",
        "operator_type",
        "ownership_type",
        "record_status",
        "facility_subtype",
    }


def test_facility_subtype_constraint_matches_taxonomy() -> None:
    from philfacilities_core.domain.taxonomy import FACILITY_SUBTYPES

    assert _constrained_values()[("facilities", "facility_subtype")] == set(FACILITY_SUBTYPES)


def test_coverage_scope_constraint_matches_taxonomy() -> None:
    from philfacilities_core.domain.taxonomy import COVERAGE_SCOPES

    assert _constrained_values()[("datasets", "coverage_scope")] == set(COVERAGE_SCOPES)


def test_facility_type_constraint_matches_taxonomy() -> None:
    assert _constrained_values()[("facilities", "facility_type")] == set(FACILITY_CATEGORIES)


def test_ownership_and_operator_constraints_match_taxonomy() -> None:
    constrained = _constrained_values()
    assert constrained[("facilities", "ownership_type")] == set(OWNERSHIP_TYPES)
    assert constrained[("facilities", "operator_type")] == set(OPERATOR_TYPES)


def test_record_status_constraint_matches_taxonomy() -> None:
    assert _constrained_values()[("facilities", "record_status")] == set(RECORD_STATUSES)


def test_function_code_constraint_matches_taxonomy() -> None:
    assert _constrained_values()[("facility_functions", "function_code")] == set(FUNCTION_CODES)


def test_designation_status_constraint_matches_taxonomy() -> None:
    from philfacilities_core.domain.taxonomy import DESIGNATION_STATUSES

    constrained = _constrained_values()[("facility_functions", "designation_status")]
    assert constrained == set(DESIGNATION_STATUSES)


def test_taxonomy_column_defaults_are_members() -> None:
    assert _column_default("ownership_type") in OWNERSHIP_TYPES
    assert _column_default("operator_type") in OWNERSHIP_TYPES
    assert _column_default("record_status") in RECORD_STATUSES
    assert _column_default("facility_kind") in FACILITY_KINDS


def test_function_codes_are_unique_upper_snake() -> None:
    assert len(FUNCTION_CODES) == len(set(FUNCTION_CODES))
    assert all(_CODE_RE.match(code) for code in FUNCTION_CODES)


def _adapter_function_code_literals() -> set[tuple[str, str]]:
    """Collect (repo-relative file, literal) for function_code assignments."""
    found: set[tuple[str, str]] = set()
    for path in sorted(INGEST_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        rel = path.relative_to(REPO_ROOT).as_posix()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.keyword)
                and node.arg == "function_code"
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                found.add((rel, node.value.value))
            elif isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values, strict=True):
                    if (
                        isinstance(key, ast.Constant)
                        and key.value == "function_code"
                        and isinstance(value, ast.Constant)
                        and isinstance(value.value, str)
                    ):
                        found.add((rel, value.value))
            elif isinstance(node, ast.Call) and node.args:
                func = node.func
                name = getattr(func, "id", None) or getattr(func, "attr", "")
                if (
                    name == "FunctionData"
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                ):
                    found.add((rel, node.args[0].value))
    return found


def test_adapter_function_code_literals_are_in_taxonomy() -> None:
    assert INGEST_SRC.is_dir(), f"ingestion sources not found at {INGEST_SRC}"
    literals = _adapter_function_code_literals()
    assert len(literals) >= 20, "scan found too few literals; path or AST logic is wrong"
    drift = {(path, value) for path, value in literals if value not in FUNCTION_CODES}
    assert drift == EXPECTED_FUNCTION_CODE_DRIFT


def _ts_label_block(path: Path, name: str) -> dict[str, str]:
    match = re.search(name + r"[^=]*=\s*\{(.*?)\n\};", path.read_text(encoding="utf-8"), re.S)
    assert match, f"{name} block not found in {path}"
    return dict(re.findall(r'^\s*([A-Za-z_0-9]+):\s*"((?:[^"\\]|\\.)*)"', match.group(1), re.M))


def test_ingest_precision_literals_are_in_taxonomy() -> None:
    """Every literal ``precision=`` in ingestion sources is a taxonomy value."""
    found: set[str] = set()
    for path in sorted(INGEST_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.keyword)
                and node.arg == "precision"
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                found.add(node.value.value)
            elif isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values, strict=True):
                    if (
                        isinstance(key, ast.Constant)
                        and key.value == "precision"
                        and isinstance(value, ast.Constant)
                        and isinstance(value.value, str)
                    ):
                        found.add(value.value)
    assert len(found) >= 2, "scan found too few precision literals; AST logic is wrong"
    assert found <= set(LOCATION_PRECISIONS)


def _literal_values_for_field(field_name: str, *, include_dicts: bool = True) -> set[str]:
    found: set[str] = set()
    for path in sorted(INGEST_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.keyword)
                and node.arg == field_name
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                found.add(node.value.value)
            elif include_dicts and isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values, strict=True):
                    if (
                        isinstance(key, ast.Constant)
                        and key.value == field_name
                        and isinstance(value, ast.Constant)
                        and isinstance(value.value, str)
                    ):
                        found.add(value.value)
    return found


def test_ingest_record_status_literals_are_in_taxonomy() -> None:
    # Kwargs only: fusion's _CANONICAL_CASE dict maps field -> transform name
    # ("lower"), which is not a status value.
    found = _literal_values_for_field("record_status", include_dicts=False)
    assert len(found) >= 2, "scan found too few record_status literals; AST logic is wrong"
    assert found <= set(RECORD_STATUSES)


def test_ingest_facility_kind_literals_are_in_taxonomy() -> None:
    found = _literal_values_for_field("facility_kind")
    assert len(found) >= 2, "scan found too few facility_kind literals; AST logic is wrong"
    assert found <= set(FACILITY_KINDS)


def _kwarg_string_constants(field_name: str) -> set[str]:
    """All string constants inside ``field_name=`` values (incl. conditionals)."""
    found: set[str] = set()
    for path in sorted(INGEST_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == field_name:
                for sub in ast.walk(node.value):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        found.add(sub.value)
    return found


def test_ingest_designation_status_literals_are_in_taxonomy() -> None:
    from philfacilities_core.domain.taxonomy import DESIGNATION_STATUSES

    found = _kwarg_string_constants("designation_status")
    # Adapters emit the taxonomy constants now; the scan guards future literals.
    assert found <= set(DESIGNATION_STATUSES)


def test_ingest_review_status_literals_are_in_taxonomy() -> None:
    from philfacilities_core.domain.taxonomy import REVIEW_STATUSES

    found = _kwarg_string_constants("review_status")
    # Domain emitters use the taxonomy constants now; guard is subset-only.
    assert found <= set(REVIEW_STATUSES)


def test_coverage_scope_literals_are_in_taxonomy() -> None:
    """Every ``coverage_scope=`` literal in ingestion sources/tests is a taxonomy scope."""
    from philfacilities_core.domain.taxonomy import COVERAGE_SCOPES

    roots = [INGEST_SRC, REPO_ROOT / "apps" / "ingestion" / "tests", REPO_ROOT / "tests"]
    found: set[str] = set()
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.keyword)
                    and node.arg == "coverage_scope"
                    and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)
                ):
                    found.add(node.value.value)
    assert found, "scan found no coverage_scope literals; AST logic is wrong"
    assert found <= set(COVERAGE_SCOPES)


def _kwarg_value_constants(field_name: str) -> set[str]:
    """String constants in ``field_name=`` values, skipping call subtrees.

    Values are direct constants or conditional (``IfExp``) branches; strings
    inside calls are payload keys/arguments (``payload.get("facility_type")``),
    not emitted values, so call subtrees are pruned.
    """
    found: set[str] = set()

    def collect(node: ast.AST) -> None:
        if isinstance(node, (ast.Call, ast.Subscript)):
            return
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.add(node.value)
            return
        for child in ast.iter_child_nodes(node):
            collect(child)

    for path in sorted(INGEST_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == field_name:
                collect(node.value)
    return found


def test_ingest_facility_type_literals_are_in_taxonomy() -> None:
    # Adapters emit taxonomy constants now; any future literal must be a category.
    found = _kwarg_value_constants("facility_type")
    assert found <= set(FACILITY_CATEGORIES)


def test_ingest_facility_subtype_literals_are_in_taxonomy() -> None:
    from philfacilities_core.domain.taxonomy import FACILITY_SUBTYPES

    found = _kwarg_value_constants("facility_subtype")
    assert len(found) >= 10, "scan found too few facility_subtype literals; AST logic is wrong"
    assert found <= set(FACILITY_SUBTYPES)


def test_ingest_inclusion_and_ownership_literals_are_in_taxonomy() -> None:
    from philfacilities_core.domain.taxonomy import INCLUSION_CLASSES, OWNERSHIP_VALUES

    inclusion = _literal_values_for_field("inclusion_class")
    assert inclusion <= set(INCLUSION_CLASSES)
    # Kwargs only: fusion's _CANONICAL_CASE dict maps field -> transform name.
    # Adapters emit taxonomy constants now, so zero literals is the guard's
    # success state (any new literal must still be a taxonomy value).
    ownership = _literal_values_for_field("ownership", include_dicts=False)
    assert ownership <= set(OWNERSHIP_VALUES)


def test_ingest_authority_and_coverage_literals_are_in_taxonomy() -> None:
    authority = _literal_values_for_field("authority_level")
    assert authority <= set(SOURCE_AUTHORITY_LEVELS)
    from philfacilities_core.domain.taxonomy import COVERAGE_SCOPES

    coverage = _kwarg_value_constants("coverage_scope")
    assert len(coverage) >= 5
    assert coverage <= set(COVERAGE_SCOPES)


def test_website_label_copies_match_taxonomy() -> None:
    """The website's offline label copies must not drift from taxonomy.py.

    Primary UI labels come from ``/v1/taxonomy``; these literals are only
    fallbacks (and, for inclusion classes, the directory filter/chip source),
    so equality here keeps the fallback honest.
    """
    from philfacilities_core.domain.taxonomy import (
        CATEGORY_LABELS,
        FACILITY_KIND_LABELS,
        INCLUSION_CLASS_LABELS,
        LOCATION_PRECISION_LABELS,
        OWNERSHIP_TYPE_LABELS,
    )

    taxonomy_ts = REPO_ROOT / "apps" / "website" / "src" / "lib" / "taxonomy.ts"
    format_ts = REPO_ROOT / "apps" / "website" / "src" / "lib" / "format.ts"
    assert _ts_label_block(taxonomy_ts, "FALLBACK_CATEGORY_LABELS") == {
        code: CATEGORY_LABELS.get(code, code) for code in FACILITY_CATEGORIES
    }
    assert _ts_label_block(taxonomy_ts, "FALLBACK_OWNERSHIP_TYPE_LABELS") == dict(
        OWNERSHIP_TYPE_LABELS
    )
    assert _ts_label_block(taxonomy_ts, "FALLBACK_FACILITY_KIND_LABELS") == dict(
        FACILITY_KIND_LABELS
    )
    assert _ts_label_block(format_ts, "INCLUSION_CLASS_LABELS") == dict(INCLUSION_CLASS_LABELS)
    assert _ts_label_block(format_ts, "PRECISION_LABELS") == dict(LOCATION_PRECISION_LABELS)
