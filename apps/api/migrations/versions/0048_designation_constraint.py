"""Remap leaked record-status designation values, then constrain designation_status.

The DTi Negosyo adapter wrote designation_status='active_in_registry' (a
record-status value) for active centers — 1,427 national rows. The raw
active flag remains in the source evidence (source_is_active); the
canonical designation becomes 'source_listed' (the source designates the
facility). Downgrade drops the constraint only; the remap is irreversible
(precedent: 0047).

Revision ID: 0048_designation_constraint
Revises: 0047_facility_subtype_constraint
Create Date: 2026-12-10
"""

from __future__ import annotations

from alembic import op
from philfacilities_core.domain.taxonomy import DESIGNATION_STATUSES
from sqlalchemy import text

revision = "0048_designation_constraint"
down_revision = "0047_facility_subtype_constraint"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        text(
            "UPDATE core.facility_functions SET designation_status = 'source_listed' "
            "WHERE designation_status = 'active_in_registry'"
        )
    )
    check = "designation_status IN ({})".format(", ".join(repr(v) for v in DESIGNATION_STATUSES))
    op.create_check_constraint(
        op.f("designation_status_allowed"), "facility_functions", check, schema="core"
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("designation_status_allowed"), "facility_functions", schema="core", type_="check"
    )
