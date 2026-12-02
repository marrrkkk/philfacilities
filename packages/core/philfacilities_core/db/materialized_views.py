"""Shared refresh helper for read-side materialized views."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

# Shared view names: the ingestion coverage-refresh hook and API migrations both
# need them. The view builder itself stays in apps/api (it depends on API read models).
MV_NAME = "stats.api_field_coverage"
MV_INDEX = "ux_api_field_coverage_field_category"


def refresh_materialized_view(session: Session, view_name: str, *, concurrent: bool = True) -> None:
    """Refresh a view outside the caller's transaction.

    CONCURRENTLY cannot run inside a transaction block, so use a short-lived
    AUTOCOMMIT connection rather than the caller's session.
    """

    keyword = (
        "REFRESH MATERIALIZED VIEW CONCURRENTLY" if concurrent else "REFRESH MATERIALIZED VIEW"
    )
    bind = session.get_bind()
    with bind.execution_options(isolation_level="AUTOCOMMIT").connect() as connection:
        connection.execute(text(f"{keyword} {view_name}"))
