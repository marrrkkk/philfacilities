"""Read helpers for the read-only ``stats.api_map_cells`` projection.

The projection is derived from public facilities with current numeric
locations. Every helper returns no rows when the view is missing or unpopulated
so the caller can use the live cluster query.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

VIEW_NAME = "stats.api_map_cells"
RESOLUTIONS = (0.01, 0.05, 0.25, 1.0)


def map_cells_available(session: Session) -> bool:
    row = session.execute(
        text(
            "SELECT ispopulated FROM pg_matviews "
            "WHERE schemaname = 'stats' AND matviewname = 'api_map_cells'"
        )
    ).first()
    return bool(row and row[0])


def choose_resolution(cell_deg: float) -> float | None:
    """Finest stored resolution at least twice as fine as the requested grid."""

    for resolution in reversed(RESOLUTIONS):
        if resolution <= cell_deg / 2:
            return resolution
    return None


def read_map_cells(session: Session, resolution: float, bbox: tuple[float, float, float, float]):
    min_lon, min_lat, max_lon, max_lat = bbox
    return session.execute(
        text(
            "SELECT ix, iy, n, sy, sx FROM stats.api_map_cells "
            "WHERE resolution_deg = :resolution "
            "AND ix BETWEEN floor(:min_lon / :resolution) AND floor(:max_lon / :resolution) "
            "AND iy BETWEEN floor(:min_lat / :resolution) AND floor(:max_lat / :resolution)"
        ),
        {
            "resolution": resolution,
            "min_lon": min_lon,
            "min_lat": min_lat,
            "max_lon": max_lon,
            "max_lat": max_lat,
        },
    ).all()
