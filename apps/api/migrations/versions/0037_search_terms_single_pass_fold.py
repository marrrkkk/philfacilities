"""Recreate the search-vocabulary view with a single-pass fold.

The view definition now lowercases inside the same ``translate()`` call that
removes diacritics instead of wrapping it in a second ``lower()`` scan. On a
national release the view tokenises 628k source records, so removing one full
pass over every value shortens the refresh materially. The rights gate and
token shape are unchanged.

Downgrade drops the projection (the API falls back to no suggestion), matching
the rationale of migration 0029: restoring an older definition here could
reintroduce a view built before the rights gate.

Revision ID: 0037_search_terms_fold
Revises: 0036_uuidv7_and_geom_index
Create Date: 2026-11-30
"""

from __future__ import annotations

from alembic import op
from philfacilities_api.search_terms_sql import (
    MV_NAME,
    create_index_statements,
    search_terms_view_sql,
)
from sqlalchemy import text

revision = "0037_search_terms_fold"
down_revision = "0036_uuidv7_and_geom_index"
branch_labels = None
depends_on = None


def _matview_exists() -> bool:
    return bool(
        op.get_bind()
        .execute(
            text(
                "SELECT 1 FROM pg_matviews "
                "WHERE schemaname = 'stats' AND matviewname = 'search_terms'"
            )
        )
        .first()
    )


def upgrade() -> None:
    if _matview_exists():
        op.execute(f"DROP MATERIALIZED VIEW {MV_NAME}")
    op.execute(f"{search_terms_view_sql()} WITH NO DATA")
    for statement in create_index_statements():
        op.execute(statement)
    op.execute(f"REFRESH MATERIALIZED VIEW {MV_NAME}")


def downgrade() -> None:
    if _matview_exists():
        op.execute(f"DROP MATERIALIZED VIEW {MV_NAME}")
