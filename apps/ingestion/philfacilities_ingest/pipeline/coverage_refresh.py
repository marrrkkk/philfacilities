"""Refresh read-side projections after a publication commit.

Field coverage (migration 0026) and the search vocabulary (migration 0028) are
read-side performance projections: a failed refresh must never fail a
publication or roll back canonical data. A missing view means migrations have
not been applied yet, which is also non-fatal.

The two views read independent snapshots and each refresh needs its own backend
because ``REFRESH MATERIALIZED VIEW CONCURRENTLY`` cannot run in a transaction
block. When both are due (the normal multi-dataset case) they are refreshed on
two separate connections in parallel instead of serially.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from philfacilities_core.db.materialized_views import MV_NAME as FIELD_COVERAGE_MV
from philfacilities_core.db.materialized_views import refresh_materialized_view
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger("philfacilities.ingest.coverage_refresh")


def refresh_all_mvs(session: Session) -> None:
    """Refresh both projections on independent connections, in parallel.

    Best-effort by design: each refresh logs and swallows its own failure so a
    stale or absent projection never fails a publication. A single-dataset run
    pays roughly the same latency as the slower of the two refreshes instead of
    their sum, and a batch run calls this exactly once at the end.
    """

    from philfacilities_core.db.search_terms import MV_NAME as SEARCH_TERMS_MV

    bind = session.get_bind()

    def _refresh(view_name: str) -> None:
        # Each worker owns its Session; the caller's Session is never shared
        # across threads. refresh_materialized_view opens an AUTOCOMMIT
        # connection because CONCURRENTLY is illegal inside a transaction.
        with Session(bind=bind, autoflush=False, expire_on_commit=False) as worker:
            refresh_materialized_view(worker, view_name)

    views = (
        FIELD_COVERAGE_MV,
        SEARCH_TERMS_MV,
        "stats.api_map_cells",
        "stats.api_statistics",
        "stats.api_coverage_dimensions",
        "stats.api_coverage_regions",
    )
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="mv-refresh") as pool:
        futures = {}
        for view in views:
            try:
                futures[pool.submit(_refresh, view)] = view
            except Exception as exc:  # pragma: no cover - defensive against pool state
                logger.warning("materialized view refresh skipped (%s): %s", view, exc)
        for future in as_completed(futures):
            view = futures[future]
            try:
                future.result()
            except Exception as exc:  # pragma: no cover - defensive against DB state
                logger.warning("materialized view refresh skipped (%s): %s", view, exc)
                failures.append(view)
    if not failures:
        # One shared data version for statistics, coverage and quality. A failed
        # view leaves the old timestamp in place: conservative, not false.
        try:
            from sqlalchemy import create_engine
            from sqlalchemy.pool import NullPool

            engine = create_engine(bind.url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
            try:
                with engine.connect() as connection:
                    connection.execute(
                        text("UPDATE stats.api_read_state SET refreshed_at = now() WHERE singleton")
                    )
            finally:
                engine.dispose()
        except Exception as exc:  # pragma: no cover - missing table or DB state
            logger.warning("read state update skipped: %s", exc)


def refresh_coverage_after_publication(session: Session) -> None:
    """Best-effort refresh; callers invoke this only after a successful commit."""

    # Both views are due together after a publication, so refresh them on
    # separate connections concurrently. Deferred batch runs call
    # refresh_all_mvs once directly instead of invoking this hook per release.
    refresh_all_mvs(session)
