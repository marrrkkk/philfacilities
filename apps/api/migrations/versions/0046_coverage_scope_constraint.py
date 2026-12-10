"""Constrain datasets.coverage_scope to the taxonomy scopes (incl. legacy NATIONAL).

Audit of the national database (2026-12-10): every distinct coverage_scope
value is in COVERAGE_SCOPES once the legacy NATIONAL alias (4 datasets,
admitted by the API contract) is included, so the constraint validates
immediately. facility_subtype deliberately stays unconstrained: 52 legacy
values (case variants, provider-role dumps, project-status values) remain
outside the taxonomy union pending data reconciliation.

Revision ID: 0046_coverage_scope_constraint
Revises: 0045_taxonomy_check_constraints
Create Date: 2026-12-10
"""

from __future__ import annotations

from alembic import op
from philfacilities_core.domain.taxonomy import COVERAGE_SCOPES

revision = "0046_coverage_scope_constraint"
down_revision = "0045_taxonomy_check_constraints"
branch_labels = None
depends_on = None


def upgrade() -> None:
    check = "coverage_scope IN ({})".format(", ".join(repr(v) for v in COVERAGE_SCOPES))
    op.create_check_constraint(op.f("coverage_scope_allowed"), "datasets", check, schema="source")


def downgrade() -> None:
    op.drop_constraint(op.f("coverage_scope_allowed"), "datasets", schema="source", type_="check")
