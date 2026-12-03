"""Read-side projections for statistics and coverage aggregates.

Both views are derived from the publication-gated canonical tables and are
refreshed after publication. The API reads them when present and populated and
falls back to the live aggregations otherwise. No projection is writable.

Revision ID: 0040_api_perf_statistics_coverage
Revises: 0039_api_perf_map_cells
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0040_api_perf_aggregates"
down_revision = "0039_api_perf_map_cells"
branch_labels = None
depends_on = None

STATISTICS_SQL = """
CREATE MATERIALIZED VIEW stats.api_statistics AS
SELECT 'dimension'::text AS kind,
       inclusion_class, ownership_type, facility_type, is_synthetic,
       NULL::text AS precision, NULL::text AS region_prefix,
       count(*)::bigint AS facility_count, NULL::bigint AS coordinate_count,
       now() AS refreshed_at
FROM core.facilities
WHERE publication_status = 'public'
GROUP BY inclusion_class, ownership_type, facility_type, is_synthetic
UNION ALL
SELECT 'location'::text, NULL, NULL, NULL, NULL,
       l.precision, substr(l.psgc_code, 1, 2),
       count(*)::bigint,
       count(*) FILTER (
           WHERE l.latitude IS NOT NULL AND l.longitude IS NOT NULL
       )::bigint,
       now()
FROM core.facility_locations l
JOIN core.facilities f ON f.id = l.facility_id
WHERE f.publication_status = 'public' AND l.is_current
GROUP BY l.precision, substr(l.psgc_code, 1, 2)
"""

COVERAGE_DIMENSIONS_SQL = """
CREATE MATERIALIZED VIEW stats.api_coverage_dimensions AS
SELECT f.inclusion_class, f.ownership_type, f.facility_type, f.facility_subtype,
       count(*)::bigint AS facility_count,
       count(*) FILTER (
           WHERE l.latitude IS NOT NULL AND l.longitude IS NOT NULL
       )::bigint AS coordinate_count,
       now() AS refreshed_at
FROM core.facilities f
LEFT JOIN core.facility_locations l
  ON l.facility_id = f.id AND l.is_current
WHERE f.publication_status = 'public'
GROUP BY f.inclusion_class, f.ownership_type, f.facility_type, f.facility_subtype
"""

COVERAGE_REGIONS_SQL = """
CREATE MATERIALIZED VIEW stats.api_coverage_regions AS
SELECT substr(l.psgc_code, 1, 2) AS region_prefix,
       count(*)::bigint AS facility_count,
       count(*) FILTER (
           WHERE l.latitude IS NOT NULL AND l.longitude IS NOT NULL
       )::bigint AS coordinate_count,
       now() AS refreshed_at
FROM core.facility_locations l
JOIN core.facilities f ON f.id = l.facility_id
WHERE f.publication_status = 'public' AND l.is_current
GROUP BY substr(l.psgc_code, 1, 2)
"""

VIEW_SQL = {
    "api_statistics": STATISTICS_SQL,
    "api_coverage_dimensions": COVERAGE_DIMENSIONS_SQL,
    "api_coverage_regions": COVERAGE_REGIONS_SQL,
}
UNIQUE_COLUMNS = {
    "api_statistics": (
        "kind, inclusion_class, ownership_type, facility_type, is_synthetic, "
        "precision, region_prefix"
    ),
    "api_coverage_dimensions": ("inclusion_class, ownership_type, facility_type, facility_subtype"),
    "api_coverage_regions": "region_prefix",
}


def upgrade() -> None:
    for name, sql in VIEW_SQL.items():
        op.execute(f"{sql} WITH NO DATA")
        op.execute(
            f"CREATE UNIQUE INDEX ux_{name}_key ON stats.{name} "
            f"({UNIQUE_COLUMNS[name]}) NULLS NOT DISTINCT"
        )
        op.execute(f"REFRESH MATERIALIZED VIEW stats.{name}")


def downgrade() -> None:
    for name in reversed(VIEW_SQL):
        op.execute(f"DROP MATERIALIZED VIEW IF EXISTS stats.{name}")
