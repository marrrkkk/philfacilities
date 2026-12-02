"""Purge derived rows for fields that no longer exist.

Dropping a canonical column or child table does not remove already-derived
assertions, fusions, change events, or correction suggestions that name the
removed attribute. Those rows are projections of source claims, not source
truth: the raw payloads remain in ``source.records``. Leaving them would let a
removed field leak through ``/v1/facilities/{id}/assertions``, the change feed,
correction intake, and fusion reports.

Revision ID: 0035_purge_stale_attributes
Revises: 0034_drop_utility_contract_type
Create Date: 2026-11-28

The deletion is a one-time cleanup. Downgrade is a no-op because derived rows
are not fabricated and the concrete source records remain available.
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import bindparam, text

revision = "0035_purge_stale_attributes"
down_revision = "0034_drop_utility_contract_type"
branch_labels = None
depends_on = None

EXACT_ATTRIBUTES = (
    "public_access_class",
    "school.resources[]",
    "service_code",
    "role_type",
    "role_entity_name",
    "utility.contract_type",
)
PREFIX_ATTRIBUTES = ("contact.",)

DERIVED_TABLES = (
    ("core", "attribute_assertions"),
    ("core", "facility_attribute_fusions"),
    ("history", "facility_change_events"),
    ("quality", "correction_suggestions"),
)


def _delete_derived_rows() -> None:
    bind = op.get_bind()
    for schema, table in DERIVED_TABLES:
        qualified = f'"{schema}"."{table}"'
        bind.execute(
            text(f"DELETE FROM {qualified} WHERE attribute_name IN :names").bindparams(
                bindparam("names", expanding=True)
            ),
            {"names": EXACT_ATTRIBUTES},
        )
        for prefix in PREFIX_ATTRIBUTES:
            bind.execute(
                text(f"DELETE FROM {qualified} WHERE attribute_name LIKE :prefix").bindparams(
                    prefix=f"{prefix}%"
                )
            )


def upgrade() -> None:
    _delete_derived_rows()


def downgrade() -> None:
    # No derived rows are restored. The source payloads they projected are
    # still in ``source.records``.
    return None
