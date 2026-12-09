"""Add a case-folded prefix index for typeahead facility names.

The suggestion endpoint now answers the first keystrokes with
``lower(display_name) LIKE 'prefix%'``. A trigram index can serve that filter,
but it still visits every matching entry through the GIN posting list. A
btree on the folded name with ``text_pattern_ops`` turns the same lookup into a
short range scan that stops as soon as the suggestion limit is filled.

Revision ID: 0042_facility_name_prefix
Revises: 0041_api_perf_read_state
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import inspect

revision = "0042_facility_name_prefix"
down_revision = "0041_api_perf_read_state"
branch_labels = None
depends_on = None

INDEX_NAME = "ix_core_facilities_display_name_lower"
TABLE_NAME = "facilities"
SCHEMA = "core"


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    existing = {index["name"] for index in inspector.get_indexes(TABLE_NAME, schema=SCHEMA)}
    if INDEX_NAME not in existing:
        op.execute(
            f"CREATE INDEX {INDEX_NAME} ON {SCHEMA}.{TABLE_NAME} "
            "(lower(display_name) text_pattern_ops)"
        )


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {SCHEMA}.{INDEX_NAME}")
