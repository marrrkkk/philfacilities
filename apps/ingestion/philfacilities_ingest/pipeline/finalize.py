"""Deterministic post-ingestion data finishing.

Source ingestion preserves claims; it does not by itself settle identity,
prefer one source-linked location, normalise display labels, or rebuild derived
fusions. Those passes were previously run by hand against the database, so a
deleted database could not be rebuilt from the preserved releases. This module
makes them one idempotent, unattended step that runs after an approved-source
group ingestion and can also be invoked on its own.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from philfacilities_core.db.models import Facility
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.campus import (
    campus_coverage_report,
    reconcile_campuses,
)
from philfacilities_ingest.domain.curated import apply_curated
from philfacilities_ingest.domain.display_names import (
    normalize_facility_display_names,
)
from philfacilities_ingest.domain.fusion import (
    auto_merge_exact_duplicates,
    build_attribute_fusions,
)
from philfacilities_ingest.domain.health_refinement import (
    normalize_health_subtypes,
    refine_health_ownership,
)
from philfacilities_ingest.domain.location_fill import (
    fill_locations_from_osm,
)
from philfacilities_ingest.domain.location_preference import (
    prefer_osm_locations,
)
from philfacilities_ingest.domain.matching import (
    generate_match_candidates,
    merge_deped_prefixed_duplicates,
)
from philfacilities_ingest.domain.psgc_fill import (
    fill_location_psgc,
)
from philfacilities_ingest.domain.psgc_spatial_fill import (
    fill_location_psgc_from_map,
    fill_location_psgc_from_polygons,
)
from philfacilities_ingest.domain.school_refinement import (
    normalize_school_subtypes,
)
from philfacilities_ingest.domain.slugs import (
    consolidate_numeric_slugs,
    normalize_facility_slugs,
)
from philfacilities_ingest.pipeline.aggregation import (
    consolidate_facilities,
    resolve_pending_match_candidates,
)

DEFAULT_LIMIT = 100_000
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CURATED_ROOT = REPO_ROOT / "data" / "curated"
DEFAULT_CAMPUS_ROOT = REPO_ROOT / "data" / "curated" / "campuses"
DEFAULT_COVERAGE_PATH = REPO_ROOT / "var" / "reports" / "data-integrity" / "campus-coverage.json"
DEFAULT_POLYGONS_ROOT = REPO_ROOT / "apps" / "website" / "public" / "atlas" / "geo" / "m"


def finalize_data(
    session: Session,
    *,
    apply: bool = True,
    limit: int = DEFAULT_LIMIT,
    only: set[str] | None = None,
    curated_path: Path | None = None,
    campus_path: Path | None = None,
    coverage_path: Path | None = None,
    polygons_path: Path | None = None,
) -> dict[str, Any]:
    """Run every deterministic data-finishing pass in dependency order.

    A dry run reports each pass without writing. An applied run commits after
    each pass so a large rebuild cannot be lost to one long transaction.

    ``curated_path``, ``campus_path``, and ``coverage_path`` are opt-in for
    library callers because a production curated input names exact refs that a
    demo or fixture database does not contain. The CLI and the approved-group
    runner pass the repository defaults so a real rebuild reproduces the
    reviewed corrections, merges, campus edges, and coverage report.
    """

    results: dict[str, Any] = {"applied": apply}

    def run(name: str, func, **kwargs) -> None:
        if only is not None and name not in only:
            results[name] = {"skipped": "not selected"}
            return
        results[name] = func(session, **kwargs)
        if apply:
            session.commit()

    def run_curated(name: str, kind: str) -> None:
        if only is not None and name not in only:
            results[name] = {"skipped": "not selected"}
        elif curated_path is None:
            results[name] = {"skipped": "no --curated-path"}
        else:
            run(name, apply_curated, path=curated_path, only=[kind], apply=apply)

    # Reviewed inputs first: corrections settle canonical values, then explicit
    # identity decisions settle which survivor the later passes operate on.
    run_curated("curated_corrections", "corrections")
    run_curated("curated_identity", "identity")

    # Geography and location evidence next: later identity passes use the
    # current location and its PSGC code.
    run("osm_location_fill", fill_locations_from_osm, apply=apply)
    run("psgc_fill", fill_location_psgc, apply=apply)
    run("osm_location_preference", prefer_osm_locations, dry_run=not apply, limit=limit)
    # Map containment is authoritative for administrative labels: a wrong
    # source-supplied PSGC code must not override the containing OSM unit.
    # Skipped (not failed) when no boundary layer has been imported yet.
    try:
        run(
            "psgc_spatial_fill",
            fill_location_psgc_from_map,
            apply=apply,
            prefer_map=True,
        )
    except ValueError as exc:
        session.rollback()
        results["psgc_spatial_fill"] = {"skipped": str(exc)}

    # PSA/COD-AB polygon containment then corrects barangay-level claims the
    # OSM boundary layer cannot adjudicate (missing or wrong polygons).
    if only is not None and "psgc_polygon_validation" not in only:
        results["psgc_polygon_validation"] = {"skipped": "not selected"}
    elif polygons_path is None:
        results["psgc_polygon_validation"] = {"skipped": "no --polygons-path"}
    else:
        try:
            run(
                "psgc_polygon_validation",
                fill_location_psgc_from_polygons,
                polygons_dir=polygons_path,
                apply=apply,
            )
        except ValueError as exc:
            session.rollback()
            results["psgc_polygon_validation"] = {"skipped": str(exc)}

    # Identity: queue, resolve deterministic candidates, then merge only the
    # pairs that pass the documented exact/evidence rules. Candidate generation
    # writes staging rows, so a dry run reports it as skipped.
    selected = only is None or "match_candidates_generate" in only
    if not selected:
        results["match_candidates_generate"] = {"skipped": "not selected"}
    elif not apply:
        results["match_candidates_generate"] = {"skipped": "dry run"}
    else:
        facility_types = [
            row[0]
            for row in session.execute(
                select(Facility.facility_type)
                .where(Facility.publication_status == "public")
                .distinct()
            ).all()
        ]
        combined: dict[str, int] = {}
        for facility_type in facility_types:
            stats = generate_match_candidates(session, facility_type=facility_type)
            session.commit()
            for key, value in stats.items():
                combined[key] = combined.get(key, 0) + value
        combined["facility_types_scanned"] = len(facility_types)
        results["match_candidates_generate"] = combined
    run(
        "match_candidates_resolve",
        resolve_pending_match_candidates,
        dry_run=not apply,
        limit=limit,
    )
    run("auto_merge_duplicates", auto_merge_exact_duplicates, dry_run=not apply, limit=limit)
    run(
        "consolidate_facilities",
        consolidate_facilities,
        dry_run=not apply,
        limit=limit,
        defer_fusion=True,
    )
    run(
        "merge_deped_prefixed_ids",
        merge_deped_prefixed_duplicates,
        dry_run=not apply,
        limit=limit,
    )

    # Curatorial clean-up: slugs before display names, then domain labels.
    run("normalize_facility_slugs", normalize_facility_slugs, dry_run=not apply, limit=limit)
    run("consolidate_numeric_slugs", consolidate_numeric_slugs, dry_run=not apply, limit=limit)
    run("normalize_display_names", normalize_facility_display_names, dry_run=not apply, limit=limit)
    run("normalize_health_subtypes", normalize_health_subtypes, dry_run=not apply, limit=limit)
    run("refine_health_ownership", refine_health_ownership, dry_run=not apply, limit=limit)
    run("normalize_school_subtypes", normalize_school_subtypes, dry_run=not apply, limit=limit)

    # Derived values last, after identity and canonical fields have settled.
    if apply:
        run("build_attribute_fusions", build_attribute_fusions)
    else:
        results["build_attribute_fusions"] = {
            "skipped": (
                "not selected"
                if only is not None and "build_attribute_fusions" not in only
                else "dry run"
            )
        }

    # Campus edges are last: every merge, name, and location pass above has
    # settled, so the manifest refs resolve against the final survivors.
    if only is not None and "campus_reconcile" not in only:
        results["campus_reconcile"] = {"skipped": "not selected"}
    elif campus_path is None:
        results["campus_reconcile"] = {"skipped": "no --campus-path"}
    else:
        run(
            "campus_reconcile",
            reconcile_campuses,
            path=campus_path,
            apply=apply,
        )

    # The census is the permanent backlog output: every candidate, its class,
    # reason, missing evidence, and owner. Writing the report is not a database
    # write, so it also runs after a dry run.
    if only is not None and "campus_coverage" not in only:
        results["campus_coverage"] = {"skipped": "not selected"}
    elif campus_path is None:
        results["campus_coverage"] = {"skipped": "no --campus-path"}
    else:
        report = campus_coverage_report(session, campus_path)
        coverage: dict[str, Any] = {
            "classes": report["classes"],
            "linked_share_top_500": report["linked_share_top_500"],
            "top_500_size": report["top_500_size"],
            "top_500_linked": report["top_500_linked"],
            "top_500_unresolved": report["top_500_unresolved"],
            "candidates": len(report["candidates"]),
            "unresolved": len(report["unresolved"]),
        }
        if coverage_path is not None:
            coverage_path.parent.mkdir(parents=True, exist_ok=True)
            coverage_path.write_text(
                json.dumps(report, indent=2, default=str) + "\n",
                encoding="utf-8",
            )
            coverage["output"] = str(coverage_path)
        results["campus_coverage"] = coverage
    return results
