"""Cover the current-location PSGC prefix lookup used by place filters.

A municipality filter resolves to one prefix and probes current locations for
it. The existing `psgc_code` btree uses the database collation, so PostgreSQL
cannot use it for `LIKE 'prefix%'` on this `en_US` database; the planner fell
back to a sequential scan of every historical location. A partial index with
`text_pattern_ops` serves both the prefix range and the `facility_id` the
caller needs, and the `IS TRUE` predicate matches the query exactly so the
planner can prove the index applies.

Revision ID: 0043_location_current_psgc
Revises: 0042_facility_name_prefix
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0043_location_current_psgc"
down_revision = "0042_facility_name_prefix"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS
                ix_core_facility_locations_current_psgc
            ON core.facility_locations (psgc_code text_pattern_ops, facility_id)
            WHERE is_current IS TRUE
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS core.ix_core_facility_locations_current_psgc")
