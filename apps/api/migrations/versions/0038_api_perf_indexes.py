"""Partial facility-type feed index for filtered public lists.

The type-filtered list was the worst browse case: the planner scanned the
updated-feed index and discarded thousands of rows. A partial index led by
``facility_type`` serves the measured query directly. The predicate is the
publication gate, so it stays correct as restricted records are added.

Revision ID: 0038_api_perf_indexes
Revises: 0037_search_terms_fold
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0038_api_perf_indexes"
down_revision = "0037_search_terms_fold"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_core_facilities_public_type_feed
            ON core.facilities (facility_type, updated_at DESC, id DESC)
            WHERE publication_status = 'public'
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS core.ix_core_facilities_public_type_feed")
