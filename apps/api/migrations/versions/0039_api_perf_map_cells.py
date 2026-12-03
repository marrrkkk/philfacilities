"""Pre-aggregated multi-resolution map cells for the unfiltered national map.

The live cluster path grouped every current public location per request. This
read-side projection stores count and coordinate sums per cell; the API picks
the finest stored resolution at least twice as fine as the requested grid and
reduces those cells into the dynamic grid. It is derived from canonical tables,
refreshed after publication, and never written by a client. A missing or
unpopulated view falls back to the live query.

Revision ID: 0039_api_perf_map_cells
Revises: 0038_api_perf_indexes
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0039_api_perf_map_cells"
down_revision = "0038_api_perf_indexes"
branch_labels = None
depends_on = None

MAP_CELLS_SQL = """
CREATE MATERIALIZED VIEW stats.api_map_cells AS
WITH points AS (
    SELECT l.latitude::float8 AS lat, l.longitude::float8 AS lon
    FROM core.facility_locations l
    JOIN core.facilities f ON f.id = l.facility_id
    WHERE l.is_current
      AND l.latitude IS NOT NULL
      AND l.longitude IS NOT NULL
      AND f.publication_status = 'public'
),
resolutions(resolution_deg) AS (
    VALUES (0.01::numeric), (0.05::numeric), (0.25::numeric), (1.0::numeric)
)
SELECT r.resolution_deg,
       floor(p.lon / r.resolution_deg)::int AS ix,
       floor(p.lat / r.resolution_deg)::int AS iy,
       count(*)::bigint AS n,
       sum(p.lat) AS sy,
       sum(p.lon) AS sx,
       now() AS refreshed_at
FROM points p
CROSS JOIN resolutions r
GROUP BY r.resolution_deg, ix, iy
"""


def upgrade() -> None:
    op.execute(f"{MAP_CELLS_SQL} WITH NO DATA")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_api_map_cells_key "
        "ON stats.api_map_cells (resolution_deg, ix, iy)"
    )
    op.execute("REFRESH MATERIALIZED VIEW stats.api_map_cells")


def downgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW IF EXISTS stats.api_map_cells")
