"""Shared refresh helper for read-side materialized views."""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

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
    # A fresh engine avoids reusing a pooled connection that the caller's
    # session still holds inside a transaction (AUTOCOMMIT cannot be changed
    # mid-transaction).
    engine = create_engine(session.get_bind().url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    try:
        with engine.connect() as connection:
            connection.execute(text(f"{keyword} {view_name}"))
    finally:
        engine.dispose()
