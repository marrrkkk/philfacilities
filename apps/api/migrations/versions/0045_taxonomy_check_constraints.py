"""Enforce taxonomy vocabularies on the columns the national data already satisfies.

Audit of the 248k-facility production database (2026-12-10) found zero
violations for ``facility_type``, ``ownership_type``, ``operator_type``,
``record_status`` and ``function_code`` against their taxonomy sets, so those
five gain check constraints built from the canonical taxonomy tuples.

Deliberately not constrained here: ``facility_subtype`` (73 values in the
database are outside the taxonomy union — a vocabulary reconciliation, not a
constraint) and ``datasets.coverage_scope`` (legacy ``NATIONAL`` value still
present). ``test_taxonomy_mirror.py`` grows when those are resolved.

Revision ID: 0045_taxonomy_check_constraints
Revises: 0044_curated_authority
Create Date: 2026-12-10
"""

from __future__ import annotations

from alembic import op
from philfacilities_core.domain.taxonomy import (
    FACILITY_CATEGORIES,
    FUNCTION_CODES,
    OPERATOR_TYPES,
    OWNERSHIP_TYPES,
    RECORD_STATUSES,
)

revision = "0045_taxonomy_check_constraints"
down_revision = "0044_curated_authority"
branch_labels = None
depends_on = None


def _in_check(column: str, values) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


CONSTRAINTS = (
    ("facilities", "facility_type_allowed", _in_check("facility_type", FACILITY_CATEGORIES)),
    ("facilities", "ownership_type_allowed", _in_check("ownership_type", OWNERSHIP_TYPES)),
    ("facilities", "operator_type_allowed", _in_check("operator_type", OPERATOR_TYPES)),
    ("facilities", "record_status_allowed", _in_check("record_status", RECORD_STATUSES)),
    ("facility_functions", "function_code_allowed", _in_check("function_code", FUNCTION_CODES)),
)


def upgrade() -> None:
    for table, name, check in CONSTRAINTS:
        op.create_check_constraint(op.f(name), table, check, schema="core")


def downgrade() -> None:
    for table, name, _check in reversed(CONSTRAINTS):
        op.drop_constraint(op.f(name), table, schema="core", type_="check")
