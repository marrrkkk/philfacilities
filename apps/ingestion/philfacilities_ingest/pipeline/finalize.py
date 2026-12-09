"""Deterministic post-ingestion data finishing.

Source ingestion preserves claims; it does not by itself settle identity,
prefer one source-linked location, normalise display labels, or rebuild derived
fusions. Those passes were previously run by hand against the database, so a
deleted database could not be rebuilt from the preserved releases. This module
makes them one idempotent, unattended step that runs after an approved-source
group ingestion and can also be invoked on its own.
"""

from __future__ import annotations

from typing import Any

from philfacilities_core.db.models import Facility
from sqlalchemy import select
from sqlalchemy.orm import Session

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


def finalize_data(
    session: Session,
    *,
    apply: bool = True,
    limit: int = DEFAULT_LIMIT,
    only: set[str] | None = None,
) -> dict[str, Any]:
    """Run every deterministic data-finishing pass in dependency order.

    A dry run reports each pass without writing. An applied run commits after
    each pass so a large rebuild cannot be lost to one long transaction.
    """

    results: dict[str, Any] = {"applied": apply}

    def run(name: str, func, **kwargs) -> None:
        if only is not None and name not in only:
            results[name] = {"skipped": "not selected"}
            return
        results[name] = func(session, **kwargs)
        if apply:
            session.commit()

    # Geography and location evidence first: later identity passes use the
    # current location and its PSGC code.
    run("osm_location_fill", fill_locations_from_osm, apply=apply)
    run("psgc_fill", fill_location_psgc, apply=apply)
    run("osm_location_preference", prefer_osm_locations, dry_run=not apply, limit=limit)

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
    return results
