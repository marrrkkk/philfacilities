"""Apply the publication gate to the search-vocabulary view.

Revision ID: 0029_search_terms_rights_gate
Revises: 0028_smart_search
Create Date: 2026-11-25

Migration 0028 built ``stats.search_terms`` from every source record linked to a
public facility. A public facility can also carry internal or restricted source
evidence, so that definition could put a restricted source key into the
did-you-mean vocabulary. This revision recreates the view from the shared
definition, which requires a rights-cleared, publication-approved (or synthetic)
dataset/release pair for source-key tokens. Facility names and current geography
are unchanged.
"""

from __future__ import annotations

from alembic import op
from philfacilities_api.search_terms_sql import (
    MV_NAME,
    create_index_statements,
    search_terms_view_sql,
)
from sqlalchemy import text

revision = "0029_search_terms_rights_gate"
down_revision = "0028_smart_search"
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
    # The previous (ungated) definition must not be restored: it could expose a
    # restricted source key as a suggestion. Dropping the projection disables
    # did-you-mean; the API falls back to no suggestion and search still works.
    if _matview_exists():
        op.execute(f"DROP MATERIALIZED VIEW {MV_NAME}")
