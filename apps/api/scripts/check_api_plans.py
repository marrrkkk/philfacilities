#!/usr/bin/env python3
"""Capture (and, later, gate) the hot read-API query plans.

This is an evidence tool, not a unit test: plans depend on real table statistics,
so it runs against the working database with literal sample parameters. Phase 0
captures plans without assertions; later phases add named assertions to
``ASSERTIONS`` as the intended access paths are implemented.

Usage:
    uv run python apps/api/scripts/check_api_plans.py \
      --capture-dir var/reports/api-perf/baseline/plans
    uv run python apps/api/scripts/check_api_plans.py --json --trigram-threshold 0.55
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

# Each entry is a self-contained EXPLAIN subject with literal parameters. Keep the
# SQL next to the name so the captured plan is reproducible without the API.
QUERIES: dict[str, str] = {
    "filtered-list": """
SELECT id FROM core.facilities
WHERE publication_status = 'public' AND facility_type = 'school'
ORDER BY updated_at DESC, id DESC
LIMIT 21
""",
    "search-page": """
SELECT f.id, f.display_name, f.updated_at,
       similarity(f.display_name, 'Silliman University') AS score
FROM core.facilities f
WHERE f.publication_status = 'public'
  AND (f.display_name ILIKE '%Silliman%' OR f.display_name % 'Silliman University')
ORDER BY score DESC, f.updated_at DESC, f.id DESC
LIMIT 21
""",
    "search-count": """
SELECT count(*) FROM core.facilities f
WHERE f.publication_status = 'public'
  AND (f.display_name ILIKE '%Silliman%' OR f.display_name % 'Silliman University')
""",
    "within-geography-ordered": """
SELECT f.id FROM core.facilities f
JOIN core.facility_locations l ON l.facility_id = f.id
WHERE f.publication_status = 'public' AND l.is_current AND l.geom IS NOT NULL
  AND ST_Intersects(l.geom, ST_MakeEnvelope(120.9,14.4,121.1,14.7,4326)::geography)
ORDER BY f.updated_at DESC
LIMIT 201
""",
    "within-geography-unordered": """
SELECT f.id FROM core.facilities f
JOIN core.facility_locations l ON l.facility_id = f.id
WHERE f.publication_status = 'public' AND l.is_current AND l.geom IS NOT NULL
  AND ST_Intersects(l.geom, ST_MakeEnvelope(120.9,14.4,121.1,14.7,4326)::geography)
LIMIT 201
""",
    "within-numeric-ordered": """
SELECT f.id FROM core.facilities f
JOIN core.facility_locations l ON l.facility_id = f.id
WHERE f.publication_status = 'public' AND l.is_current
  AND l.latitude IS NOT NULL AND l.longitude IS NOT NULL
  AND l.latitude BETWEEN 14.4 AND 14.7 AND l.longitude BETWEEN 120.9 AND 121.1
ORDER BY f.updated_at DESC
LIMIT 201
""",
    "within-numeric-unordered": """
SELECT f.id FROM core.facilities f
JOIN core.facility_locations l ON l.facility_id = f.id
WHERE f.publication_status = 'public' AND l.is_current
  AND l.latitude IS NOT NULL AND l.longitude IS NOT NULL
  AND l.latitude BETWEEN 14.4 AND 14.7 AND l.longitude BETWEEN 120.9 AND 121.1
LIMIT 201
""",
    "nearby": """
SELECT f.id, nearest.distance
FROM (VALUES (ST_SetSRID(ST_MakePoint(121.0, 14.6), 4326)::geography)) p(pt)
CROSS JOIN LATERAL (
    SELECT l.facility_id, l.geom <-> p.pt AS distance
    FROM core.facility_locations l
    JOIN core.facilities f2 ON f2.id = l.facility_id
    WHERE f2.publication_status = 'public' AND l.is_current AND l.geom IS NOT NULL
      AND ST_DWithin(l.geom, p.pt, 5000)
    ORDER BY l.geom <-> p.pt
    LIMIT 51
) nearest
JOIN core.facilities f ON f.id = nearest.facility_id
ORDER BY nearest.distance
""",
    "map-national": """
SELECT floor(((ix + 0.5) * 0.25 - 116.9) / 1.144) AS cell_lon,
       floor(((iy + 0.5) * 0.25 - 4.5) / 1.144) AS cell_lat,
       sum(n) AS n,
       sum(sy) / sum(n) AS latitude,
       sum(sx) / sum(n) AS longitude
FROM stats.api_map_cells
WHERE resolution_deg = 0.25
  AND ix BETWEEN floor(116.9 / 0.25) AND floor(126.7 / 0.25)
  AND iy BETWEEN floor(4.5 / 0.25) AND floor(21.2 / 0.25)
GROUP BY 1, 2
ORDER BY n DESC
LIMIT 801
""",
    "statistics": """
SELECT kind, count(*), sum(facility_count), sum(coordinate_count)
FROM stats.api_statistics
GROUP BY kind
""",
    "coverage": """
SELECT inclusion_class, ownership_type, facility_type, facility_subtype,
       sum(facility_count), sum(coordinate_count)
FROM stats.api_coverage_dimensions
GROUP BY inclusion_class, ownership_type, facility_type, facility_subtype
""",
}

# Phase 0 captures only. Phases 1-3 extend this mapping with required plan tokens.
MUST_NOT: dict[str, tuple[str, ...]] = {"nearby": ("Sort",)}

ASSERTIONS: dict[str, tuple[str, ...]] = {
    "filtered-list": ("ix_core_facilities_public_type_feed",),
    "within-numeric-unordered": ("ix_core_facility_locations_current_lat_lon",),
    "nearby": ("ix_core_facility_locations_current_geom",),
    "map-national": ("api_map_cells",),
    "statistics": ("api_statistics",),
    "coverage": ("api_coverage_dimensions",),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-url",
        default=os.environ.get("PHILFACILITIES_DATABASE_URL", ""),
        help="defaults to PHILFACILITIES_DATABASE_URL",
    )
    parser.add_argument("--capture-dir", help="write one .txt plan per query to this folder")
    parser.add_argument("--json", action="store_true", help="machine-readable summary")
    parser.add_argument(
        "--trigram-threshold",
        type=float,
        default=None,
        help="optional pg_trgm.similarity_threshold applied to the session",
    )
    args = parser.parse_args()

    if not args.database_url:
        print(
            "A database URL is required (--database-url or PHILFACILITIES_DATABASE_URL)",
            file=sys.stderr,
        )
        return 2
    if args.trigram_threshold is not None and not 0.0 <= args.trigram_threshold <= 1.0:
        parser.error("--trigram-threshold must be between 0 and 1")

    capture_dir = Path(args.capture_dir) if args.capture_dir else None
    if capture_dir:
        capture_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(args.database_url)
    summaries: list[dict[str, object]] = []
    failures: list[str] = []
    with engine.connect() as connection:
        connection.exec_driver_sql("SET jit = off")
        if args.trigram_threshold is not None:
            connection.execute(
                text("SELECT set_config('pg_trgm.similarity_threshold', :value, false)"),
                {"value": str(args.trigram_threshold)},
            )
            connection.commit()
        connection.commit()
        for name, sql in QUERIES.items():
            with connection.begin():
                if name == "nearby":
                    connection.execute(text("SET LOCAL enable_bitmapscan = off"))
                plan = "\n".join(
                    row[0] for row in connection.execute(text(f"EXPLAIN (ANALYZE, BUFFERS) {sql}"))
                )
            missing = [token for token in ASSERTIONS.get(name, ()) if token not in plan]
            missing += [token for token in MUST_NOT.get(name, ()) if token in plan]
            if missing:
                failures.append(f"{name}: missing {missing}")
            if capture_dir:
                (capture_dir / f"explain-{name}.txt").write_text(
                    f"-- {name}\nSET jit = off;\n"
                    + (
                        f"SELECT set_config('pg_trgm.similarity_threshold', "
                        f"'{args.trigram_threshold}', false);\n"
                        if args.trigram_threshold is not None
                        else ""
                    )
                    + f"EXPLAIN (ANALYZE, BUFFERS)\n{sql}\n\n{plan}\n",
                    encoding="utf-8",
                )
            summaries.append(
                {
                    "name": name,
                    "chars": len(plan),
                    "assertions": list(ASSERTIONS.get(name, ())),
                    "missing": missing,
                }
            )

    if args.json:
        print(json.dumps(summaries, indent=2))
    else:
        for row in summaries:
            flag = "FAIL" if row["missing"] else "ok  "
            print(f"{flag} {row['name']!s:<28} {row['chars']:>6} chars")
    if failures:
        print("PLAN GATE FAILED:\n" + "\n".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
