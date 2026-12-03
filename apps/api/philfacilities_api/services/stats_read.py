"""Read-side helpers for the aggregate projections.

Every helper returns no rows when a view is missing or unpopulated so the API
falls back to the live publication-gated query. Projections are derived only;
they never write canonical data and never widen the publication gate.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

STATISTICS_VIEWS = ("api_statistics",)
COVERAGE_VIEWS = ("api_coverage_dimensions", "api_coverage_regions")


def _populated(session: Session, names: tuple[str, ...]) -> bool:
    rows = session.execute(
        text(
            "SELECT matviewname, ispopulated FROM pg_matviews "
            "WHERE schemaname = 'stats' AND matviewname = ANY(:names)"
        ),
        {"names": list(names)},
    ).all()
    return len(rows) == len(names) and all(row[1] for row in rows)


def read_state_timestamp(session: Session) -> datetime | None:
    try:
        row = session.execute(
            text("SELECT refreshed_at FROM stats.api_read_state WHERE singleton")
        ).first()
    except Exception:
        # Migration 0041 not applied, or a partial rollback. The caller falls
        # back to request time, which is the pre-performance behaviour.
        return None
    return row[0] if row else None


def statistics_projection_available(session: Session) -> bool:
    return _populated(session, STATISTICS_VIEWS)


def coverage_projections_available(session: Session) -> bool:
    return _populated(session, COVERAGE_VIEWS)


def read_statistics_groups(session: Session):
    dimension_rows = session.execute(
        text(
            "SELECT inclusion_class, ownership_type, facility_type, is_synthetic, "
            "facility_count FROM stats.api_statistics WHERE kind = 'dimension'"
        )
    ).all()
    location_rows = session.execute(
        text(
            "SELECT precision, region_prefix, facility_count, coordinate_count "
            "FROM stats.api_statistics WHERE kind = 'location'"
        )
    ).all()
    return dimension_rows, location_rows


def read_coverage_dimension_groups(session: Session):
    return session.execute(
        text(
            "SELECT inclusion_class, ownership_type, facility_type, facility_subtype, "
            "facility_count, coordinate_count FROM stats.api_coverage_dimensions"
        )
    ).all()


def read_coverage_region_groups(session: Session):
    return session.execute(
        text(
            "SELECT region_prefix, facility_count, coordinate_count FROM stats.api_coverage_regions"
        )
    ).all()
