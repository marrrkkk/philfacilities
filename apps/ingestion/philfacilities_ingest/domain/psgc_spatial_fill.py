"""Fill location PSGC codes from OSM administrative boundary containment.

A facility point already present on the map is direct evidence of the
administrative unit that contains it. This module intersects those points with
the preserved OSM boundary layer (``geo.osm_admin_boundaries``) and writes the
deepest unambiguous containing PSGC code.

Source-supplied codes are never replaced with a same-level or conflicting map
value by default. A null code is filled; with ``refine=True`` a code is upgraded
only when the map value is a descendant of the current code. ``prefer_map=True``
makes the containing map unit authoritative and replaces same-level or
different-branch source codes, while never downgrading a more specific source
code. Every write keeps an ``AttributeAssertion`` linked to the location's
source record, so the original source claim remains available. A facility whose
point is outside every resolved boundary stays unknown.
"""

from __future__ import annotations

import json
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import shapely
from philfacilities_core.db.models import (
    AdministrativeUnit,
    AttributeAssertion,
    Facility,
    FacilityLocation,
)
from philfacilities_core.domain.taxonomy import REVIEW_STATUS_DERIVED
from shapely.geometry import Point, shape
from shapely.strtree import STRtree
from sqlalchemy import select, text
from sqlalchemy.orm import Session

import philfacilities_ingest.native as native
from philfacilities_ingest.domain.psgc_fill import (
    MAX_IDS_PER_QUERY,
    GeographyIndex,
    _existing_psgc_claims,
    _latest_real_release,
)
from philfacilities_ingest.pipeline.osm_boundaries import SPATIAL_RESOLUTION_VERSION

# Outcomes reported for each examined location.
FILL = "fill"
REFINE = "refine"
REFINE_AVAILABLE = "refine_available"
OVERRIDE = "override"
SAME = "same"
CURRENT_MORE_SPECIFIC = "current_more_specific"
CONFLICT = "conflict"
NO_BOUNDARY = "no_boundary"
POLYGON_CONFLICT = "polygon_conflict"
INCONSISTENT = "inconsistent"
UNKNOWN_CODE = "unknown_code"
NO_COORDINATES = "no_coordinates"
NO_SOURCE_RECORD = "no_source_record"

WRITE_OUTCOMES = frozenset({FILL, REFINE, OVERRIDE})

POLYGON_RESOLUTION_VERSION = "psgc-polygon-v1"


@dataclass(frozen=True)
class BoundaryFeature:
    psgc_code: str
    admin_level: int
    geographic_level: str | None
    parent_psgc_code: str | None
    geom: Any


@dataclass(frozen=True)
class BoundaryLookup:
    outcome: str
    psgc_code: str | None = None
    admin_level: int | None = None


@dataclass(frozen=True)
class SpatialDecision:
    outcome: str
    psgc_code: str | None = None
    admin_level: int | None = None
    geographic_level: str | None = None
    method: str | None = None


@dataclass
class SpatialFillStats:
    examined: int = 0
    filled: int = 0
    refined: int = 0
    overridden: int = 0
    refinable: int = 0
    applied: int = 0
    refine_enabled: bool = False
    prefer_map: bool = False
    geography_release: str | None = None
    boundary_release: str | None = None
    boundaries: int = 0
    outcomes: Counter[str] = field(default_factory=Counter)
    by_level: Counter[str] = field(default_factory=Counter)
    by_method: Counter[str] = field(default_factory=Counter)
    rows: list[dict[str, Any]] = field(default_factory=list)
    conflict_samples: list[dict[str, Any]] = field(default_factory=list)
    unresolved_samples: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self, *, include_rows: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "generated_at": datetime.now(UTC).isoformat(),
            "version": SPATIAL_RESOLUTION_VERSION,
            "geography_release": self.geography_release,
            "boundary_release": self.boundary_release,
            "boundaries": self.boundaries,
            "refine_enabled": self.refine_enabled,
            "prefer_map": self.prefer_map,
            "examined": self.examined,
            "filled": self.filled,
            "refined": self.refined,
            "overridden": self.overridden,
            "refinable": self.refinable,
            "applied": self.applied,
            "outcomes": dict(sorted(self.outcomes.items())),
            "by_level": dict(sorted(self.by_level.items())),
            "by_method": dict(sorted(self.by_method.items())),
            "conflict_samples": self.conflict_samples,
            "unresolved_samples": self.unresolved_samples,
        }
        if include_rows:
            payload["rows"] = self.rows
        return payload


class BoundaryIndex:
    """Point-in-polygon index over resolved boundaries for one PSGC release."""

    def __init__(
        self,
        features: Iterable[BoundaryFeature],
        geography: GeographyIndex,
    ) -> None:
        self.features = list(features)
        self.geography = geography
        self._tree = STRtree([feature.geom for feature in self.features]) if self.features else None

    def lookup(self, latitude: float, longitude: float) -> BoundaryLookup:
        if self._tree is None:
            return BoundaryLookup(NO_BOUNDARY)
        point = Point(longitude, latitude)
        hits = self._tree.query(point, predicate="covered_by")
        if len(hits) == 0:
            return BoundaryLookup(NO_BOUNDARY)
        matched = [self.features[int(index)] for index in hits]
        best_level = max(feature.admin_level for feature in matched)
        deepest = {feature.psgc_code for feature in matched if feature.admin_level == best_level}
        if len(deepest) != 1:
            return BoundaryLookup(POLYGON_CONFLICT, admin_level=best_level)
        code = next(iter(deepest))
        # A point can be covered by boundaries whose codes disagree about the
        # hierarchy (stale or overlapping OSM polygons). Only trust the deepest
        # code when every other containing code is its ancestor or itself.
        for feature in matched:
            if feature.psgc_code == code:
                continue
            if not self.geography.is_ancestor(feature.psgc_code, code):
                return BoundaryLookup(INCONSISTENT, admin_level=best_level)
        return BoundaryLookup("resolved", psgc_code=code, admin_level=best_level)


def classify(
    current_code: str | None,
    lookup: BoundaryLookup,
    geography: GeographyIndex,
    *,
    refine: bool = False,
    prefer_map: bool = False,
) -> SpatialDecision:
    """Decide what a map containment means for the location's current code.

    ``prefer_map`` makes the containing map unit authoritative for a
    coordinate-bearing location: it refines as usual, and it replaces a
    same-level or different-branch source code instead of preserving it. The
    source claim remains available in its original assertion.
    """

    if lookup.outcome != "resolved" or lookup.psgc_code is None:
        return SpatialDecision(lookup.outcome, admin_level=lookup.admin_level)
    code = lookup.psgc_code
    feature = geography.by_code.get(code)
    decision = SpatialDecision(
        FILL,
        psgc_code=code,
        admin_level=lookup.admin_level,
        geographic_level=feature.geographic_level if feature else None,
        method="osm_boundary_containment",
    )
    if current_code is None:
        return decision
    if current_code == code:
        return SpatialDecision(
            SAME,
            psgc_code=code,
            admin_level=lookup.admin_level,
            geographic_level=decision.geographic_level,
        )
    if current_code not in geography.by_code:
        if prefer_map:
            return SpatialDecision(
                OVERRIDE,
                psgc_code=code,
                admin_level=lookup.admin_level,
                geographic_level=decision.geographic_level,
                method="osm_boundary_override",
            )
        return SpatialDecision(
            UNKNOWN_CODE,
            psgc_code=code,
            admin_level=lookup.admin_level,
            geographic_level=decision.geographic_level,
        )
    if geography.is_ancestor(current_code, code):
        write = refine or prefer_map
        return SpatialDecision(
            REFINE if write else REFINE_AVAILABLE,
            psgc_code=code,
            admin_level=lookup.admin_level,
            geographic_level=decision.geographic_level,
            method="osm_boundary_refinement" if write else None,
        )
    if geography.is_ancestor(code, current_code):
        return SpatialDecision(
            CURRENT_MORE_SPECIFIC,
            psgc_code=code,
            admin_level=lookup.admin_level,
            geographic_level=decision.geographic_level,
        )
    if prefer_map:
        return SpatialDecision(
            OVERRIDE,
            psgc_code=code,
            admin_level=lookup.admin_level,
            geographic_level=decision.geographic_level,
            method="osm_boundary_override",
        )
    return SpatialDecision(
        CONFLICT,
        psgc_code=code,
        admin_level=lookup.admin_level,
        geographic_level=decision.geographic_level,
    )


def load_barangay_polygons(polygons_dir: Path, municipality_code: str) -> list[BoundaryFeature]:
    """Load one municipality's PSA/COD-AB barangay polygons from atlas GeoJSON.

    Files are named by the COD-AB municipality id: the PSGC code without its
    leading zero (`405628000.json` for PSGC `0405628000`), which stays
    10 digits for regions >= 10 (`1705910000.json` for Romblon). Feature ids
    follow the same rule and are left-padded to the 10-digit PSGC form.
    A missing file yields no features so the caller can skip that
    municipality instead of guessing.
    """

    root = Path(polygons_dir)
    path = next(
        (
            candidate
            for candidate in (
                root / f"{municipality_code.lstrip('0')}.json",
                root / f"{municipality_code}.json",
            )
            if candidate.exists()
        ),
        None,
    )
    if path is None:
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    features: list[BoundaryFeature] = []
    for feature in payload.get("features", []):
        properties = feature.get("properties") or {}
        raw_id = str(properties.get("id") or "")
        geometry = feature.get("geometry")
        if not raw_id.isdigit() or not geometry:
            continue
        geom = shape(geometry)
        if geom.is_empty:
            continue
        if not geom.is_valid:
            geom = shapely.make_valid(geom)
        parent = str(properties.get("parent") or "")
        features.append(
            BoundaryFeature(
                psgc_code=raw_id.zfill(10),
                admin_level=10,
                geographic_level="barangay",
                parent_psgc_code=parent.zfill(10) if parent.isdigit() else municipality_code,
                geom=geom,
            )
        )
    return features


def polygon_containment_decision(
    current_code: str | None,
    lookup: BoundaryLookup,
    geography: GeographyIndex,
) -> SpatialDecision:
    """Resolve a containing barangay against any current code level.

    Unlike a source-supplied code in the same municipality, a null, province,
    region, or different-branch municipality code carries no barangay claim to
    preserve: the containing polygon fills or overrides it (`prefer_map`
    semantics, recorded as `psgc-polygon-v1` assertions by the caller).
    """

    if lookup.outcome != "resolved" or lookup.psgc_code is None:
        return SpatialDecision(lookup.outcome, admin_level=lookup.admin_level)
    decision = classify(current_code, lookup, geography, prefer_map=True)
    method = {
        FILL: "psgc_polygon_fill",
        REFINE: "psgc_polygon_refinement",
        OVERRIDE: "psgc_polygon_override",
    }.get(decision.outcome)
    return SpatialDecision(
        decision.outcome,
        psgc_code=decision.psgc_code,
        admin_level=decision.admin_level,
        geographic_level=decision.geographic_level,
        method=method,
    )


def load_municipality_bboxes(
    polygons_dir: str | Path,
) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Municipality bboxes from the atlas `index.json`, keyed by 10-digit PSGC code.

    The index sits beside the municipality directory (`geo/index.json` next to
    `geo/m/`); a directory or test fixture that carries its own `index.json`
    is honoured first. A missing/unreadable index yields no candidates, so
    callers without one only ever check a location's claimed municipality.
    """

    root = Path(polygons_dir)
    path = next((c for c in (root / "index.json", root.parent / "index.json") if c.exists()), None)
    if path is None:
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    bboxes: list[tuple[str, tuple[float, float, float, float]]] = []
    for entry in payload.get("municipalities", []):
        raw_id = str(entry.get("id") or "")
        bbox = entry.get("b")
        if not raw_id.isdigit() or not isinstance(bbox, list) or len(bbox) != 4:
            continue
        try:
            west, south, east, north = (float(value) for value in bbox)
        except (TypeError, ValueError):
            continue
        bboxes.append((raw_id.zfill(10), (west, south, east, north)))
    return bboxes


def municipality_codes_containing(
    bboxes: list[tuple[str, tuple[float, float, float, float]]],
    latitude: float,
    longitude: float,
) -> list[str]:
    """Municipality PSGC codes whose atlas bbox contains the point, in index order."""

    return [
        code
        for code, (west, south, east, north) in bboxes
        if west <= longitude <= east and south <= latitude <= north
    ]


def polygon_validation_decision(
    current_code: str,
    index: BoundaryIndex,
    geography: GeographyIndex,
    latitude: float,
    longitude: float,
) -> SpatialDecision:
    """Decide a PSGC claim against PSA/COD-AB polygon containment.

    A resolved containing barangay overrides a conflicting barangay claim
    (`prefer_map` semantics) and refines a municipality-level code down to
    its containing barangay. A point outside every polygon of its
    municipality downgrades an existing barangay claim to the municipality
    rather than keeping a barangay the map evidence contradicts; a code
    already at municipality level has nothing to downgrade. Conflicts stay
    unchanged.
    """

    lookup = index.lookup(latitude, longitude)
    if lookup.outcome == "resolved":
        return polygon_containment_decision(current_code, lookup, geography)
    if lookup.outcome == NO_BOUNDARY:
        municipality = current_code[:7] + "000"
        if current_code != municipality and municipality in geography.by_code:
            return SpatialDecision(
                OVERRIDE,
                psgc_code=municipality,
                admin_level=6,
                geographic_level="municipality",
                method="psgc_polygon_downgrade",
            )
        if current_code == municipality:
            return SpatialDecision(
                SAME,
                psgc_code=current_code,
                admin_level=6,
                geographic_level="municipality",
            )
    return SpatialDecision(lookup.outcome, admin_level=lookup.admin_level)


POINT_TEMP_TABLE = "tmp_psgc_points"
BOUNDARY_TEMP_TABLE = "tmp_psgc_subdivided"


def load_sql_boundary_lookups(
    session: Session, geography: GeographyIndex
) -> tuple[dict[tuple[str, str], BoundaryLookup], str | None, int]:
    """Resolve point containment in PostgreSQL instead of a Shapely STRtree.

    Large boundaries are subdivided and indexed once in a session temp table;
    current location points are COPYed as plain coordinate strings. One spatial
    join yields the containing boundaries for every point, and the existing
    deepest-code/ancestor rules are applied to those rows in Python. No polygon
    WKB is decoded into Shapely objects in the ingest process.
    """

    connection = session.connection()
    connection.execute(text(f"DROP TABLE IF EXISTS pg_temp.{BOUNDARY_TEMP_TABLE}"))
    connection.execute(
        text(
            f"""
            CREATE TEMP TABLE {BOUNDARY_TEMP_TABLE} AS
            SELECT boundary.psgc_code, boundary.admin_level,
                   boundary.geographic_level, boundary.parent_psgc_code, piece.geom
            FROM geo.osm_admin_boundaries boundary
            CROSS JOIN LATERAL ST_Subdivide(boundary.geom, 64) AS piece(geom)
            WHERE boundary.psgc_code IS NOT NULL
              AND boundary.geom IS NOT NULL
              AND ST_IsValid(boundary.geom)
            """
        )
    )
    connection.execute(
        text(
            f"CREATE INDEX ix_{BOUNDARY_TEMP_TABLE}_geom ON {BOUNDARY_TEMP_TABLE} USING gist (geom)"
        )
    )

    coordinates = session.execute(
        select(FacilityLocation.latitude, FacilityLocation.longitude)
        .join(Facility, Facility.id == FacilityLocation.facility_id)
        .where(
            FacilityLocation.is_current.is_(True),
            FacilityLocation.geom.is_not(None),
            FacilityLocation.latitude.is_not(None),
            FacilityLocation.longitude.is_not(None),
            Facility.is_synthetic.is_(False),
        )
    ).all()
    points = {(str(float(latitude)), str(float(longitude))) for latitude, longitude in coordinates}

    connection.execute(text(f"DROP TABLE IF EXISTS pg_temp.{POINT_TEMP_TABLE}"))
    connection.execute(
        text(f"CREATE TEMP TABLE {POINT_TEMP_TABLE} (latitude text, longitude text) ON COMMIT DROP")
    )
    cursor = connection.connection.dbapi_connection.cursor()
    try:
        with cursor.copy(
            f"COPY {POINT_TEMP_TABLE} (latitude, longitude) FROM STDIN WITH (FORMAT binary)"
        ) as writer:
            writer.write(native.pg_copy_header())
            for latitude, longitude in points:
                writer.write(
                    native.pg_copy_row(
                        [native.encode_text(latitude), native.encode_text(longitude)]
                    )
                )
            writer.write(native.pg_truncator())
    finally:
        cursor.close()

    matches = session.execute(
        text(
            f"""
            SELECT points.latitude, points.longitude, boundary.psgc_code,
                   boundary.admin_level
            FROM {POINT_TEMP_TABLE} points
            JOIN {BOUNDARY_TEMP_TABLE} boundary
              ON ST_Covers(
                  boundary.geom,
                  ST_SetSRID(
                      ST_MakePoint(points.longitude::double precision,
                                   points.latitude::double precision),
                      4326
                  )
              )
            """
        )
    ).all()
    grouped: dict[tuple[str, str], list[tuple[str, int]]] = defaultdict(list)
    for latitude, longitude, code, level in matches:
        grouped[(latitude, longitude)].append((code, int(level)))

    lookups: dict[tuple[str, str], BoundaryLookup] = {}
    for point, hits in grouped.items():
        best_level = max(level for _code, level in hits)
        deepest = {code for code, level in hits if level == best_level}
        if len(deepest) != 1:
            lookups[point] = BoundaryLookup(POLYGON_CONFLICT, admin_level=best_level)
            continue
        code = next(iter(deepest))
        if any(other != code and not geography.is_ancestor(other, code) for other, _level in hits):
            lookups[point] = BoundaryLookup(INCONSISTENT, admin_level=best_level)
            continue
        lookups[point] = BoundaryLookup("resolved", psgc_code=code, admin_level=best_level)

    release_label = session.scalar(
        text(
            "SELECT release_label FROM geo.osm_admin_boundaries "
            "WHERE psgc_code IS NOT NULL AND geom IS NOT NULL AND ST_IsValid(geom) "
            "ORDER BY id LIMIT 1"
        )
    )
    boundary_count = session.scalar(
        text(
            "SELECT count(*) FROM geo.osm_admin_boundaries "
            "WHERE psgc_code IS NOT NULL AND geom IS NOT NULL AND ST_IsValid(geom)"
        )
    )
    return lookups, release_label, int(boundary_count or 0)


def _coordinate_rows(session: Session, *, batch_size: int = MAX_IDS_PER_QUERY):
    statement = (
        select(FacilityLocation, Facility.slug)
        .join(Facility, Facility.id == FacilityLocation.facility_id)
        .where(
            FacilityLocation.is_current.is_(True),
            FacilityLocation.geom.is_not(None),
            Facility.is_synthetic.is_(False),
        )
        .order_by(FacilityLocation.facility_id)
        .execution_options(yield_per=batch_size)
    )
    return session.execute(statement).partitions(batch_size)


def _apply_decision(
    session: Session,
    location: FacilityLocation,
    decision: SpatialDecision,
    existing_claims: set[tuple[uuid.UUID, uuid.UUID, str]],
    *,
    version: str = SPATIAL_RESOLUTION_VERSION,
) -> bool:
    """Write one map-derived code and its source-linked assertion."""

    record_id = location.source_record_id
    if location.psgc_code == decision.psgc_code or record_id is None:
        return False
    location.psgc_code = decision.psgc_code
    claim = (location.facility_id, record_id, decision.psgc_code)
    if claim not in existing_claims:
        existing_claims.add(claim)
        session.add(
            AttributeAssertion(
                facility_id=location.facility_id,
                source_record_id=record_id,
                attribute_name="psgc_code",
                source_field="geom",
                raw_value=f"{location.latitude},{location.longitude}",
                normalized_value=decision.psgc_code,
                transformation_version=version,
                review_status=REVIEW_STATUS_DERIVED,
            )
        )
    return True


def fill_location_psgc_from_map(
    session: Session,
    *,
    apply: bool = False,
    refine: bool = False,
    prefer_map: bool = False,
    report_path: str | Path | None = None,
) -> SpatialFillStats:
    """Fill or refine current-location PSGC codes from map containment.

    Without ``apply`` the command only reports the planned changes. ``refine``
    upgrades a non-null code only when the containing map unit is a descendant
    of the current code. ``prefer_map`` treats the containing map unit as
    authoritative: it overrides same-level and different-branch source codes,
    keeping the original source claim in its existing assertion.
    """

    release = _latest_real_release(session)
    if release is None:
        raise ValueError("No real PSGC release is loaded; refusing to use synthetic geography.")
    geography = GeographyIndex(
        session.scalars(
            select(AdministrativeUnit).where(AdministrativeUnit.release_id == release.id)
        ).all()
    )
    lookups, boundary_release, boundary_count = load_sql_boundary_lookups(session, geography)
    if not boundary_count:
        raise ValueError(
            "No resolved OSM administrative boundaries are loaded; "
            "run import-osm-boundaries --apply first."
        )
    stats = SpatialFillStats(
        refine_enabled=refine,
        prefer_map=prefer_map,
        geography_release=release.release_label,
        boundary_release=boundary_release,
        boundaries=boundary_count,
    )
    existing_claims = _existing_psgc_claims(session) if apply else set()

    for partition in _coordinate_rows(session):
        for location, slug in partition:
            stats.examined += 1
            if location.latitude is None or location.longitude is None:
                stats.outcomes[NO_COORDINATES] += 1
                continue
            lookup = lookups.get(
                (str(float(location.latitude)), str(float(location.longitude))),
                BoundaryLookup(NO_BOUNDARY),
            )
            decision = classify(
                location.psgc_code,
                lookup,
                geography,
                refine=refine,
                prefer_map=prefer_map,
            )
            if decision.outcome in WRITE_OUTCOMES and location.source_record_id is None:
                stats.outcomes[NO_SOURCE_RECORD] += 1
                continue
            stats.outcomes[decision.outcome] += 1
            if decision.outcome == FILL:
                stats.filled += 1
            elif decision.outcome == REFINE:
                stats.refined += 1
            elif decision.outcome == OVERRIDE:
                stats.overridden += 1
            elif decision.outcome == REFINE_AVAILABLE:
                stats.refinable += 1
            if decision.outcome in WRITE_OUTCOMES and decision.psgc_code:
                if decision.geographic_level:
                    stats.by_level[decision.geographic_level] += 1
                if decision.method:
                    stats.by_method[decision.method] += 1
                stats.rows.append(
                    {
                        "facility_id": str(location.facility_id),
                        "facility_slug": slug,
                        "previous_psgc_code": location.psgc_code,
                        "psgc_code": decision.psgc_code,
                        "outcome": decision.outcome,
                        "admin_level": decision.admin_level,
                        "geographic_level": decision.geographic_level,
                        "latitude": str(location.latitude),
                        "longitude": str(location.longitude),
                        "source_record_id": str(location.source_record_id),
                    }
                )
                if apply and _apply_decision(session, location, decision, existing_claims):
                    stats.applied += 1
            elif decision.outcome == CONFLICT and len(stats.conflict_samples) < 200:
                stats.conflict_samples.append(
                    {
                        "facility_id": str(location.facility_id),
                        "facility_slug": slug,
                        "current_psgc_code": location.psgc_code,
                        "map_psgc_code": decision.psgc_code,
                        "admin_level": decision.admin_level,
                        "geographic_level": decision.geographic_level,
                        "latitude": str(location.latitude),
                        "longitude": str(location.longitude),
                    }
                )
            elif (
                decision.outcome in {INCONSISTENT, POLYGON_CONFLICT}
                and len(stats.unresolved_samples) < 200
            ):
                stats.unresolved_samples.append(
                    {
                        "facility_id": str(location.facility_id),
                        "facility_slug": slug,
                        "current_psgc_code": location.psgc_code,
                        "outcome": decision.outcome,
                        "admin_level": decision.admin_level,
                        "latitude": str(location.latitude),
                        "longitude": str(location.longitude),
                    }
                )
        if apply:
            session.flush()

    if apply:
        session.commit()
    if report_path is not None:
        target = Path(report_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(stats.to_dict(), indent=2, default=str) + "\n",
            encoding="utf-8",
        )
    return stats


def _pointed_location_rows(session: Session, *, batch_size: int = MAX_IDS_PER_QUERY):
    """Every current pointed location, whatever PSGC level it currently carries.

    Barangay-level codes are validated against containment and
    municipality-level codes refine down to the containing barangay; locations
    with a missing or coarser code (or a point in a neighbouring municipality)
    are resolved through the atlas municipality bboxes instead.
    """

    statement = (
        select(FacilityLocation, Facility.slug)
        .join(Facility, Facility.id == FacilityLocation.facility_id)
        .where(
            FacilityLocation.is_current.is_(True),
            FacilityLocation.geom.is_not(None),
            FacilityLocation.latitude.is_not(None),
            FacilityLocation.longitude.is_not(None),
            Facility.is_synthetic.is_(False),
        )
        .order_by(FacilityLocation.facility_id)
        .execution_options(yield_per=batch_size)
    )
    return session.execute(statement).partitions(batch_size)


def fill_location_psgc_from_polygons(
    session: Session,
    polygons_dir: str | Path,
    *,
    apply: bool = False,
) -> SpatialFillStats:
    """Resolve every pointed location to its containing PSA/COD-AB barangay.

    Source-supplied barangay codes (for example HOT's `adm4_pcode` join) are
    overridden when the point lies in a different barangay polygon, and
    downgraded to the municipality when it lies in none of them.
    Municipality-level codes refine down to the containing barangay. Locations
    with no code, a province/region-level code, or a point that lies in a
    neighbouring municipality are resolved through the atlas `index.json`
    municipality bboxes, so a mapped facility lands on its actual barangay
    wherever in the Philippines its point falls. Municipalities without a
    polygon file are skipped. Every write keeps a derived, source-linked
    assertion (`psgc-polygon-v1`); without ``apply`` the pass only reports
    planned changes.
    """

    release = _latest_real_release(session)
    if release is None:
        raise ValueError("No real PSGC release is loaded; refusing to use synthetic geography.")
    geography = GeographyIndex(
        session.scalars(
            select(AdministrativeUnit).where(AdministrativeUnit.release_id == release.id)
        ).all()
    )
    stats = SpatialFillStats(
        refine_enabled=True,
        prefer_map=True,
        geography_release=release.release_label,
        boundary_release="PSA/COD-AB atlas polygons",
    )
    existing_claims = _existing_psgc_claims(session) if apply else set()
    root = Path(polygons_dir)
    bboxes = load_municipality_bboxes(root)
    indexes: dict[str, BoundaryIndex] = {}
    missing: set[str] = set()

    def get_index(municipality: str) -> BoundaryIndex | None:
        if municipality in missing:
            return None
        index = indexes.get(municipality)
        if index is not None:
            return index
        features = load_barangay_polygons(root, municipality)
        stats.boundaries += len(features)
        if not features:
            missing.add(municipality)
            return None
        index = BoundaryIndex(features, geography)
        indexes[municipality] = index
        return index

    search_cache: dict[tuple[tuple[str, str], tuple[str, ...]], BoundaryLookup] = {}

    def search_lookup(
        latitude: float, longitude: float, *, exclude: tuple[str, ...] = ()
    ) -> BoundaryLookup:
        """The single containing barangay across bbox-candidate municipalities."""

        cache_key = ((str(latitude), str(longitude)), exclude)
        if cache_key in search_cache:
            return search_cache[cache_key]
        resolved: set[str] = set()
        ambiguous = False
        for code in municipality_codes_containing(bboxes, latitude, longitude):
            if code in exclude:
                continue
            index = get_index(code)
            if index is None:
                continue
            hit = index.lookup(latitude, longitude)
            if hit.outcome == "resolved":
                if hit.psgc_code in geography.by_code:
                    resolved.add(hit.psgc_code)
            elif hit.outcome in {POLYGON_CONFLICT, INCONSISTENT}:
                ambiguous = True
        if len(resolved) == 1 and not ambiguous:
            lookup = BoundaryLookup("resolved", psgc_code=next(iter(resolved)), admin_level=10)
        elif resolved or ambiguous:
            lookup = BoundaryLookup(POLYGON_CONFLICT, admin_level=10)
        else:
            lookup = BoundaryLookup(NO_BOUNDARY)
        search_cache[cache_key] = lookup
        return lookup

    for partition in _pointed_location_rows(session):
        for location, slug in partition:
            stats.examined += 1
            assert location.latitude is not None and location.longitude is not None
            latitude = float(location.latitude)
            longitude = float(location.longitude)
            current = location.psgc_code
            # Barangay and municipality codes name a claimed municipality;
            # province/region/null codes do not (their 5:8 slice is "000").
            claimed = (
                current[:7] + "000"
                if current and len(current) == 10 and current[5:8] != "000"
                else None
            )
            claimed_index = get_index(claimed) if claimed else None
            if claimed and claimed_index is not None:
                assert current is not None
                lookup = claimed_index.lookup(latitude, longitude)
                if lookup.outcome == NO_BOUNDARY:
                    neighbour = search_lookup(latitude, longitude, exclude=(claimed,))
                    decision = (
                        polygon_containment_decision(current, neighbour, geography)
                        if neighbour.outcome == "resolved"
                        else polygon_validation_decision(
                            current, claimed_index, geography, latitude, longitude
                        )
                    )
                else:
                    decision = polygon_validation_decision(
                        current, claimed_index, geography, latitude, longitude
                    )
            else:
                lookup = search_lookup(latitude, longitude)
                decision = (
                    polygon_containment_decision(current, lookup, geography)
                    if lookup.outcome == "resolved"
                    else SpatialDecision(lookup.outcome, admin_level=lookup.admin_level)
                )
            if decision.outcome in WRITE_OUTCOMES and location.source_record_id is None:
                stats.outcomes[NO_SOURCE_RECORD] += 1
                continue
            stats.outcomes[decision.outcome] += 1
            if decision.outcome == FILL:
                stats.filled += 1
            elif decision.outcome == OVERRIDE:
                stats.overridden += 1
            elif decision.outcome == REFINE:
                stats.refined += 1
            if decision.outcome in WRITE_OUTCOMES and decision.psgc_code:
                if decision.geographic_level:
                    stats.by_level[decision.geographic_level] += 1
                if decision.method:
                    stats.by_method[decision.method] += 1
                stats.rows.append(
                    {
                        "facility_id": str(location.facility_id),
                        "facility_slug": slug,
                        "previous_psgc_code": location.psgc_code,
                        "psgc_code": decision.psgc_code,
                        "outcome": decision.outcome,
                        "admin_level": decision.admin_level,
                        "geographic_level": decision.geographic_level,
                        "method": decision.method,
                        "latitude": str(location.latitude),
                        "longitude": str(location.longitude),
                        "source_record_id": str(location.source_record_id),
                    }
                )
                if apply and _apply_decision(
                    session,
                    location,
                    decision,
                    existing_claims,
                    version=POLYGON_RESOLUTION_VERSION,
                ):
                    stats.applied += 1
        if apply:
            session.flush()

    if apply:
        session.commit()
    return stats
