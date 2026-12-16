from __future__ import annotations

import csv
import io
import math
from collections import namedtuple
from contextlib import ExitStack
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from geoalchemy2.types import Geography
from philfacilities_core.db.models import (
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    HealthAccreditation,
)
from sqlalchemy import Float, and_, cast, func, literal, or_, select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..csv_safety import sanitize_csv_cell
from ..db import get_db
from ..errors import ApiError
from ..pagination import (
    clamp_limit,
    decode_cursor,
    decode_relevance_cursor,
    encode_cursor,
    encode_relevance_cursor,
)
from ..schemas import (
    AccreditationOut,
    AttributeAssertionOut,
    ChangeListResponse,
    FacilityDetail,
    FacilityKind,
    FacilityListResponse,
    FacilityMapCluster,
    FacilityMapPoint,
    FacilityMapPointsResponse,
    FacilityMapResponse,
    FacilityType,
    InclusionClass,
    NearbyItem,
    NearbyResponse,
    OperatorType,
    OwnershipType,
    SourceEvidence,
)
from ..services import (
    build_facility_compact,
    build_facility_detail,
    build_summaries,
    choose_resolution,
    did_you_mean,
    facility_search_scores,
    facility_trigram_threshold,
    load_attribute_assertions,
    load_source_evidence,
    lookup_places,
    map_cells_available,
    parse_query,
    project_compact_list_item,
    public_source_record_condition,
    read_map_cells,
)
from .common import get_public_facility
from .query import facility_conditions

ClusterRow = namedtuple("ClusterRow", "cell_lon cell_lat count latitude longitude")

router = APIRouter(prefix="/facilities", tags=["facilities"])
settings = get_settings()

FacilityTypeFilter = FacilityType
OwnershipFilter = Literal["government", "private", "unknown"]
PrecisionFilter = Literal[
    "gps_verified", "field_verified", "source_gps", "map_geocoded", "barangay_centroid", "unknown"
]


def _parse_bbox(raw: str, *, max_area: float | None = None) -> tuple[float, float, float, float]:
    """Parse and validate a ``min_lon,min_lat,max_lon,max_lat`` viewport."""

    try:
        values = [float(part) for part in raw.split(",")]
    except (TypeError, ValueError) as exc:
        raise ApiError(
            400, "invalid_bbox", "bbox must be min_lon,min_lat,max_lon,max_lat."
        ) from exc
    if len(values) != 4:
        raise ApiError(400, "invalid_bbox", "bbox must be min_lon,min_lat,max_lon,max_lat.")
    min_lon, min_lat, max_lon, max_lat = values
    if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
        raise ApiError(400, "invalid_bbox", "bbox coordinates are outside valid ranges.")
    if max_area is not None and (max_lon - min_lon) * (max_lat - min_lat) > max_area:
        raise ApiError(
            400,
            "bbox_too_large",
            "The requested bounding box is too large; zoom in or narrow the viewport.",
            {"max_area_deg2": max_area},
        )
    return min_lon, min_lat, max_lon, max_lat


@router.get("", response_model=FacilityListResponse, summary="Search and list facilities")
def list_facilities(
    db: Annotated[Session, Depends(get_db)],
    type: FacilityTypeFilter | None = None,
    facility_type: FacilityTypeFilter | None = Query(
        None, description="Alias for `type`; both are accepted and equivalent."
    ),
    subtype: str | None = Query(None, max_length=80),
    inclusion_class: InclusionClass | None = None,
    ownership: OwnershipFilter | None = None,
    ownership_type: OwnershipType | None = None,
    operator_type: OperatorType | None = None,
    facility_kind: FacilityKind | None = None,
    function: str | None = Query(None, max_length=60),
    capability: str | None = Query(
        None,
        max_length=40,
        description="Audited health capability code (see /v1/taxonomy health_capabilities).",
    ),
    q: str | None = Query(None, max_length=200),
    psgc: str | None = Query(None, max_length=12),
    region_code: str | None = Query(None, max_length=12),
    province_code: str | None = Query(None, max_length=12),
    municipality_code: str | None = Query(None, max_length=12),
    barangay_code: str | None = Query(None, max_length=12),
    source: str | None = Query(None, max_length=40),
    has_coordinates: bool | None = None,
    location_precision: PrecisionFilter | None = None,
    reference_period_start: date | None = Query(
        None, description="Start of the source-release reference period (inclusive)."
    ),
    reference_period_end: date | None = Query(
        None, description="End of the source-release reference period (inclusive)."
    ),
    updated_since: datetime | None = None,
    limit: int = Query(20, ge=1),
    cursor: str | None = None,
    total: bool = Query(True, description="Set false to skip the count(*) query."),
    view: Literal["full", "compact"] = Query(
        "full", description="compact returns twelve-key cards instead of full summaries."
    ),
    sort: Literal["updated", "relevance"] = Query(
        "updated",
        description="relevance ranks q matches best-first and needs its own cursor.",
    ),
    ignore_intent: str | None = Query(
        None, description="Comma-separated intent fields removed by a directory chip."
    ),
):
    relevance = sort == "relevance" and bool(q and q.strip())
    ignored_fields = {field.strip() for field in (ignore_intent or "").split(",") if field.strip()}
    plan = None
    intent_only = False
    did_you_mean_value = None
    applied_intent: list = []
    suggested_intent: list = []
    with ExitStack() as search_scope:
        if relevance:
            base = parse_query(q, keep_intent_fields=ignored_fields)
            parsed = parse_query(
                q,
                place_matches=lookup_places(db, base),
                keep_intent_fields=ignored_fields,
            )
            # A query that is only a category or place ("school", "hospital in
            # Manila") is already fully expressed by its intent filters. Running
            # the text-score union would scan every facility just to return a
            # constant score, so let the indexed filter path answer it instead.
            intent_only = parsed.intent_only
            if not intent_only:
                search_scope.enter_context(facility_trigram_threshold(db))
                plan = facility_search_scores(q, parsed=parsed, session=db)
            visible_intent = parsed.active_intent
            applied_intent = [
                item.as_dict() for item in visible_intent if item.confidence == "applied"
            ]
            suggested_intent = [
                item.as_dict() for item in visible_intent if item.confidence == "suggested"
            ]
            # Only high-confidence intent becomes an actual filter. An explicit
            # filter from the caller always wins, and chips are removable in the UI.
            detected = {
                item.field: item.value
                for item in parsed.active_intent
                if item.confidence == "applied"
            }
        else:
            detected = {}

        effective_type = facility_type or type or detected.get("type")
        effective_region = region_code or detected.get("region_code")
        effective_province = province_code or detected.get("province_code")
        effective_municipality = municipality_code or detected.get("municipality_code")
        effective_barangay = barangay_code or detected.get("barangay_code")
        effective_capability = capability or detected.get("capability")

        conditions = facility_conditions(
            session=db,
            facility_type=effective_type,
            facility_subtype=subtype,
            inclusion_class=inclusion_class,
            ownership=ownership,
            ownership_type=ownership_type,
            operator_type=operator_type,
            facility_kind=facility_kind,
            function=function,
            capability=effective_capability,
            q=None if relevance else q,
            psgc=psgc,
            region_code=effective_region,
            province_code=effective_province,
            municipality_code=effective_municipality,
            barangay_code=effective_barangay,
            source=source,
            has_coordinates=has_coordinates,
            location_precision=location_precision,
            reference_period_start=reference_period_start,
            reference_period_end=reference_period_end,
            updated_since=updated_since,
        )
        selected_limit = clamp_limit(limit, settings.max_page_size, settings.default_page_size)

        score_column = (
            plan.scores.c.score
            if relevance and plan is not None and plan.scores is not None
            else None
        )
        # A window count on the first relevance page evaluates the scored set once.
        # Cursor pages keep the separate count: a count after the cursor predicate
        # would report remaining rows, and carrying the total in the cursor would
        # change the cursor contract. Browse and total=false are unchanged.
        use_window_count = bool(total and score_column is not None and cursor is None)
        count_over = func.count().over().label("total_count") if use_window_count else None
        if use_window_count:
            total_count = 0  # replaced by the window count when rows exist
        else:
            count_query = select(func.count()).select_from(Facility)
            if score_column is not None:
                count_query = count_query.outerjoin(
                    plan.scores, plan.scores.c.facility_id == Facility.id
                ).where(score_column.is_not(None))
            total_count = (db.scalar(count_query.where(*conditions)) or 0) if total else None

        if score_column is not None:
            columns = [Facility, score_column]
            if count_over is not None:
                columns.append(count_over)
            query = select(*columns).outerjoin(
                plan.scores, plan.scores.c.facility_id == Facility.id
            )
            # DESC sorts NULLS FIRST in PostgreSQL: without this, every unmatched
            # public facility outranks the actual matches.
            query = query.where(plan.scores.c.facility_id.is_not(None), *conditions)
        else:
            query = select(Facility, cast(literal(None), Float).label("score"))
            query = query.where(*conditions)
        if cursor:
            if relevance and intent_only:
                _last_score, last_updated, last_id = decode_relevance_cursor(cursor)
                query = query.where(
                    or_(
                        Facility.updated_at < last_updated,
                        and_(Facility.updated_at == last_updated, Facility.id < last_id),
                    )
                )
            elif score_column is not None:
                last_score, last_updated, last_id = decode_relevance_cursor(cursor)
                query = query.where(
                    or_(
                        score_column < last_score,
                        and_(
                            score_column == last_score,
                            or_(
                                Facility.updated_at < last_updated,
                                and_(
                                    Facility.updated_at == last_updated,
                                    Facility.id < last_id,
                                ),
                            ),
                        ),
                    )
                )
            else:
                updated_at, facility_id = decode_cursor(cursor)
                query = query.where(
                    or_(
                        Facility.updated_at < updated_at,
                        and_(Facility.updated_at == updated_at, Facility.id < facility_id),
                    )
                )

        if score_column is not None:
            query = query.order_by(
                score_column.desc(), Facility.updated_at.desc(), Facility.id.desc()
            )
        else:
            query = query.order_by(Facility.updated_at.desc(), Facility.id.desc())
        rows = list(db.execute(query.limit(selected_limit + 1)).all())
    if use_window_count and rows:
        total_count = int(rows[0][-1])
    has_more = len(rows) > selected_limit
    rows = rows[:selected_limit]
    facilities = [row[0] for row in rows]
    scores = [0.5] * len(rows) if intent_only else [row[1] for row in rows]
    summaries = build_summaries(db, facilities)

    weak = relevance and (
        not rows
        or (
            scores
            and any(score is not None for score in scores)
            and max(float(score) for score in scores if score is not None) < 0.45
        )
    )
    if weak:
        did_you_mean_value = did_you_mean(db, parsed)

    if relevance and has_more and summaries:
        last = summaries[-1]
        next_cursor = encode_relevance_cursor(
            float(scores[-1]) if scores and scores[-1] is not None else 0.0,
            last.updated_at,
            last.id,
        )
    elif has_more and summaries:
        next_cursor = encode_cursor(summaries[-1].updated_at, summaries[-1].id)
    else:
        next_cursor = None

    extra = {
        "next_cursor": next_cursor,
        "has_more": has_more,
        "total": total_count,
        "limit": selected_limit,
        "scores": [float(score) if score is not None else None for score in scores]
        if relevance
        else None,
        "did_you_mean": did_you_mean_value,
        "applied_intent": applied_intent,
        "suggested_intent": suggested_intent,
        "sort": sort,
    }
    if view == "compact":
        # Same page, same gate, same loaders; only the projection is smaller.
        return JSONResponse(
            content={
                "items": [
                    project_compact_list_item(item).model_dump(mode="json") for item in summaries
                ],
                **extra,
            }
        )
    return FacilityListResponse(items=summaries, **extra)


@router.get("/within", response_model=FacilityMapResponse, summary="Facilities inside a bbox")
def facilities_within(
    db: Annotated[Session, Depends(get_db)],
    bbox: str = Query(..., description="min_lon,min_lat,max_lon,max_lat"),
    type: FacilityTypeFilter | None = None,
    facility_type: FacilityTypeFilter | None = Query(
        None, description="Alias for `type`; both are accepted and equivalent."
    ),
    subtype: str | None = Query(None, max_length=80),
    inclusion_class: InclusionClass | None = None,
    ownership: OwnershipFilter | None = None,
    ownership_type: OwnershipType | None = None,
    operator_type: OperatorType | None = None,
    facility_kind: FacilityKind | None = None,
    function: str | None = Query(None, max_length=60),
    capability: str | None = Query(
        None,
        max_length=40,
        description="Audited health capability code (see /v1/taxonomy health_capabilities).",
    ),
    q: str | None = Query(None, max_length=200),
    psgc: str | None = Query(None, max_length=12),
    region_code: str | None = Query(None, max_length=12),
    province_code: str | None = Query(None, max_length=12),
    municipality_code: str | None = Query(None, max_length=12),
    barangay_code: str | None = Query(None, max_length=12),
    source: str | None = Query(None, max_length=40),
    location_precision: PrecisionFilter | None = None,
    reference_period_start: date | None = None,
    reference_period_end: date | None = None,
    updated_since: datetime | None = None,
    limit: int = Query(200, ge=1),
    sort: Literal["updated", "none", "distance"] = Query(
        "updated",
        description=(
            "updated keeps newest-first ordering; none is unordered and not "
            "cursor-stable; distance orders from the bbox centre."
        ),
    ),
):
    min_lon, min_lat, max_lon, max_lat = _parse_bbox(bbox, max_area=settings.max_bbox_area_deg2)
    selected_limit = min(limit, settings.max_map_features)
    conditions = facility_conditions(
        session=db,
        facility_type=facility_type or type,
        facility_subtype=subtype,
        inclusion_class=inclusion_class,
        ownership=ownership,
        ownership_type=ownership_type,
        operator_type=operator_type,
        facility_kind=facility_kind,
        function=function,
        capability=capability,
        q=q,
        psgc=psgc,
        region_code=region_code,
        province_code=province_code,
        municipality_code=municipality_code,
        barangay_code=barangay_code,
        source=source,
        location_precision=location_precision,
        reference_period_start=reference_period_start,
        reference_period_end=reference_period_end,
        updated_since=updated_since,
    )
    query = (
        select(Facility)
        .join(FacilityLocation, FacilityLocation.facility_id == Facility.id)
        .where(*conditions, FacilityLocation.is_current.is_(True))
    )
    if sort == "none":
        # Numeric bounds on the partial (latitude, longitude) index let the
        # planner stop at the limit instead of sorting every geography match.
        # The publication gate and every caller filter are unchanged.
        query = query.where(
            FacilityLocation.latitude.is_not(None),
            FacilityLocation.longitude.is_not(None),
            FacilityLocation.latitude.between(min_lat, max_lat),
            FacilityLocation.longitude.between(min_lon, max_lon),
        )
    else:
        envelope = cast(func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326), Geography)
        query = query.where(
            FacilityLocation.geom.is_not(None),
            func.ST_Intersects(FacilityLocation.geom, envelope),
        )
    if sort == "distance":
        centre = cast(
            func.ST_SetSRID(
                func.ST_MakePoint((min_lon + max_lon) / 2, (min_lat + max_lat) / 2), 4326
            ),
            Geography,
        )
        query = query.order_by(FacilityLocation.geom.op("<->")(centre))
    elif sort == "updated":
        query = query.order_by(Facility.updated_at.desc())
    facilities = list(db.scalars(query.limit(selected_limit + 1)).all())
    truncated = len(facilities) > selected_limit
    facilities = facilities[:selected_limit]
    return FacilityMapResponse(
        items=build_summaries(db, facilities),
        limit=selected_limit,
        truncated=truncated,
        bbox=bbox,
    )


@router.get(
    "/map",
    response_model=FacilityMapPointsResponse,
    summary="Clustered map points for a viewport",
)
def facilities_map(
    db: Annotated[Session, Depends(get_db)],
    bbox: str = Query(..., description="min_lon,min_lat,max_lon,max_lat"),
    zoom: int = Query(6, ge=0, le=22, description="Client zoom level; tunes cluster density."),
    type: FacilityTypeFilter | None = None,
    facility_type: FacilityTypeFilter | None = Query(
        None, description="Alias for `type`; both are accepted and equivalent."
    ),
    subtype: str | None = Query(None, max_length=80),
    inclusion_class: InclusionClass | None = None,
    ownership: OwnershipFilter | None = None,
    ownership_type: OwnershipType | None = None,
    operator_type: OperatorType | None = None,
    facility_kind: FacilityKind | None = None,
    function: str | None = Query(None, max_length=60),
    capability: str | None = Query(
        None,
        max_length=40,
        description="Audited health capability code (see /v1/taxonomy health_capabilities).",
    ),
    q: str | None = Query(None, max_length=200),
    psgc: str | None = Query(None, max_length=12),
    region_code: str | None = Query(None, max_length=12),
    province_code: str | None = Query(None, max_length=12),
    municipality_code: str | None = Query(None, max_length=12),
    barangay_code: str | None = Query(None, max_length=12),
    source: str | None = Query(None, max_length=40),
    location_precision: PrecisionFilter | None = None,
    reference_period_start: date | None = None,
    reference_period_end: date | None = None,
    updated_since: datetime | None = None,
):
    """Return viewport points or a bounded grid of count clusters.

    The browser map cannot download hundreds of thousands of full facility
    summaries. This endpoint asks only for the coordinates and labels it needs,
    and switches to server-side clusters once the viewport exceeds
    ``max_map_points``. The viewport is never rejected for being large: wide
    zoom levels return a small number of large count circles instead of failing.
    """

    min_lon, min_lat, max_lon, max_lat = _parse_bbox(bbox)
    conditions = facility_conditions(
        session=db,
        facility_type=facility_type or type,
        facility_subtype=subtype,
        inclusion_class=inclusion_class,
        ownership=ownership,
        ownership_type=ownership_type,
        operator_type=operator_type,
        facility_kind=facility_kind,
        function=function,
        capability=capability,
        q=q,
        psgc=psgc,
        region_code=region_code,
        province_code=province_code,
        municipality_code=municipality_code,
        barangay_code=barangay_code,
        source=source,
        location_precision=location_precision,
        reference_period_start=reference_period_start,
        reference_period_end=reference_period_end,
        updated_since=updated_since,
    )
    # The probe only needs the coordinate columns. Using numeric bounds lets
    # PostgreSQL stop as soon as the page is full, and the partial btree index
    # on current (latitude, longitude) avoids building a national bitmap from
    # the GiST geography index. Latitude/longitude are the map's authoritative
    # point; the geography column is a derived convenience for other queries.
    point_filters = (
        *conditions,
        FacilityLocation.is_current.is_(True),
        FacilityLocation.latitude.is_not(None),
        FacilityLocation.longitude.is_not(None),
        FacilityLocation.latitude.between(min_lat, max_lat),
        FacilityLocation.longitude.between(min_lon, max_lon),
    )
    probe = db.execute(
        select(
            Facility.id,
            Facility.slug,
            Facility.display_name,
            Facility.facility_type,
            Facility.inclusion_class,
            FacilityLocation.latitude,
            FacilityLocation.longitude,
            FacilityLocation.precision,
        )
        .select_from(FacilityLocation)
        .join(Facility, Facility.id == FacilityLocation.facility_id)
        .where(*point_filters)
        .limit(settings.max_map_points + 1)
    ).all()

    if len(probe) <= settings.max_map_points:
        probe = sorted(probe, key=lambda row: row.display_name.casefold())
        return FacilityMapPointsResponse(
            bbox=bbox,
            zoom=zoom,
            total=len(probe),
            mode="points",
            points=[
                FacilityMapPoint(
                    id=row.id,
                    slug=row.slug,
                    name=row.display_name,
                    facility_type=row.facility_type,
                    inclusion_class=row.inclusion_class,
                    precision=row.precision or "unknown",
                    latitude=float(row.latitude),
                    longitude=float(row.longitude),
                )
                for row in probe
            ],
        )

    # Grid cells are sized from the viewport area and the result total, so a
    # national viewport and a city viewport both stay under the cluster budget.
    # The zoom level adds detail on dense city views without changing the cap.
    width = max_lon - min_lon
    height = max_lat - min_lat
    zoom_budget = min(settings.max_map_clusters, 2 ** max(0, zoom - 2))
    total_budget = min(settings.max_map_clusters, max(16, len(probe) // 4))
    target_cells = max(zoom_budget, total_budget)
    cell_deg = max(math.sqrt((width * height) / target_cells), 1e-6)
    longitude_cell = func.floor((cast(FacilityLocation.longitude, Float) - min_lon) / cell_deg)
    latitude_cell = func.floor((cast(FacilityLocation.latitude, Float) - min_lat) / cell_deg)
    range_filters = (
        *conditions,
        FacilityLocation.is_current.is_(True),
        FacilityLocation.latitude.between(min_lat, max_lat),
        FacilityLocation.longitude.between(min_lon, max_lon),
    )
    # The projection is unfiltered by design. Any non-bbox filter stays on the
    # live query so it cannot silently return unfiltered counts.
    unfiltered = not any(
        (
            facility_type or type,
            subtype,
            inclusion_class,
            ownership,
            ownership_type,
            operator_type,
            facility_kind,
            function,
            q,
            psgc,
            region_code,
            province_code,
            municipality_code,
            barangay_code,
            source,
            location_precision,
            reference_period_start,
            reference_period_end,
            updated_since,
        )
    )
    rows = []
    truncated = False
    cells_used = False
    total_count = 0
    resolution = choose_resolution(cell_deg) if unfiltered and map_cells_available(db) else None
    if resolution is not None:
        cells = read_map_cells(db, resolution, (min_lon, min_lat, max_lon, max_lat))
        buckets: dict[tuple[int, int], list[float]] = {}
        for ix, iy, n, sy, sx in cells:
            centre_lon = (ix + 0.5) * resolution
            centre_lat = (iy + 0.5) * resolution
            target = (
                math.floor((centre_lon - min_lon) / cell_deg),
                math.floor((centre_lat - min_lat) / cell_deg),
            )
            bucket = buckets.setdefault(target, [0, 0.0, 0.0])
            bucket[0] += int(n)
            bucket[1] += float(sy)
            bucket[2] += float(sx)
        if buckets:
            total_count = sum(bucket[0] for bucket in buckets.values())
            ordered = sorted(buckets.items(), key=lambda item: (-item[1][0], item[0]))
            truncated = len(ordered) > settings.max_map_clusters
            rows = [
                ClusterRow(
                    target[0],
                    target[1],
                    bucket[0],
                    bucket[1] / bucket[0],
                    bucket[2] / bucket[0],
                )
                for target, bucket in ordered[: settings.max_map_clusters]
            ]
            cells_used = True
    if not cells_used:
        for _attempt in range(4):
            rows = db.execute(
                select(
                    longitude_cell.label("cell_lon"),
                    latitude_cell.label("cell_lat"),
                    func.count().label("count"),
                    func.avg(cast(FacilityLocation.latitude, Float)).label("latitude"),
                    func.avg(cast(FacilityLocation.longitude, Float)).label("longitude"),
                )
                .select_from(FacilityLocation)
                .join(Facility, Facility.id == FacilityLocation.facility_id)
                .where(*range_filters)
                .group_by(longitude_cell, latitude_cell)
                .order_by(func.count().desc(), longitude_cell, latitude_cell)
                .limit(settings.max_map_clusters + 1)
            ).all()
            if len(rows) <= settings.max_map_clusters:
                break
            cell_deg *= 1.5
        else:
            truncated = True
            rows = rows[: settings.max_map_clusters]
        total_count = sum(row.count for row in rows)
    return FacilityMapPointsResponse(
        bbox=bbox,
        zoom=zoom,
        total=total_count,
        mode="clusters",
        clusters=[
            FacilityMapCluster(
                latitude=float(row.latitude),
                longitude=float(row.longitude),
                count=row.count,
                label=f"{row.count:,} facilit{'y' if row.count == 1 else 'ies'}",
            )
            for row in rows
        ],
        cell_deg=cell_deg,
        truncated=truncated,
    )


@router.get("/nearby", response_model=NearbyResponse, summary="Facilities near a point")
def facilities_nearby(
    db: Annotated[Session, Depends(get_db)],
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius_m: int = Query(5000, ge=1),
    type: FacilityTypeFilter | None = None,
    facility_type: FacilityTypeFilter | None = Query(
        None, description="Alias for `type`; both are accepted and equivalent."
    ),
    subtype: str | None = Query(None, max_length=80),
    inclusion_class: InclusionClass | None = None,
    ownership: OwnershipFilter | None = None,
    ownership_type: OwnershipType | None = None,
    operator_type: OperatorType | None = None,
    facility_kind: FacilityKind | None = None,
    function: str | None = Query(None, max_length=60),
    capability: str | None = Query(
        None,
        max_length=40,
        description="Audited health capability code (see /v1/taxonomy health_capabilities).",
    ),
    q: str | None = Query(None, max_length=200),
    psgc: str | None = Query(None, max_length=12),
    region_code: str | None = Query(None, max_length=12),
    province_code: str | None = Query(None, max_length=12),
    municipality_code: str | None = Query(None, max_length=12),
    barangay_code: str | None = Query(None, max_length=12),
    source: str | None = Query(None, max_length=40),
    location_precision: PrecisionFilter | None = None,
    reference_period_start: date | None = None,
    reference_period_end: date | None = None,
    updated_since: datetime | None = None,
    limit: int = Query(50, ge=1),
):
    if radius_m > settings.max_nearby_radius_m:
        raise ApiError(
            400,
            "radius_too_large",
            "The requested radius is too large.",
            {"max_radius_m": settings.max_nearby_radius_m},
        )
    selected_limit = min(limit, settings.max_map_features)
    conditions = facility_conditions(
        session=db,
        facility_type=facility_type or type,
        facility_subtype=subtype,
        inclusion_class=inclusion_class,
        ownership=ownership,
        ownership_type=ownership_type,
        operator_type=operator_type,
        facility_kind=facility_kind,
        function=function,
        capability=capability,
        q=q,
        psgc=psgc,
        region_code=region_code,
        province_code=province_code,
        municipality_code=municipality_code,
        barangay_code=barangay_code,
        source=source,
        location_precision=location_precision,
        reference_period_start=reference_period_start,
        reference_period_end=reference_period_end,
        updated_since=updated_since,
    )
    point = cast(func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326), Geography)
    # Lateral KNN: the inner ORDER BY <-> LIMIT lets the GiST KNN scan stop
    # after the page, while the radius filter and publication gate stay inside
    # the lateral so the limit counts only eligible rows. The scoped setting
    # prevents the planner from choosing a bitmap scan + exact-distance sort.
    distance = FacilityLocation.geom.op("<->")(point)
    nearest = (
        # Cast to Float: selecting the raw <-> result makes GeoAlchemy2 type
        # it as Geography, which then binds ST_AsBinary(double) on read.
        select(
            FacilityLocation.facility_id.label("facility_id"),
            cast(distance, Float).label("distance"),
        )
        .join(Facility, Facility.id == FacilityLocation.facility_id)
        .where(
            *conditions,
            FacilityLocation.is_current.is_(True),
            FacilityLocation.geom.is_not(None),
            func.ST_DWithin(FacilityLocation.geom, point, radius_m),
        )
        .order_by(distance)
        .limit(selected_limit + 1)
        .lateral("nearest")
    )
    db.execute(text("SET LOCAL enable_bitmapscan = off"))
    query = (
        select(Facility, nearest.c.distance)
        .join(nearest, nearest.c.facility_id == Facility.id)
        .order_by(nearest.c.distance)
    )
    rows = list(db.execute(query).all())
    truncated = len(rows) > selected_limit
    rows = rows[:selected_limit]
    summaries = build_summaries(db, [facility for facility, _distance in rows])
    items = [
        NearbyItem(**summary.model_dump(), distance_m=float(distance))
        for summary, (_facility, distance) in zip(summaries, rows, strict=True)
    ]
    return NearbyResponse(
        items=items,
        center={"lat": lat, "lon": lon},
        radius_m=radius_m,
        limit=selected_limit,
        truncated=truncated,
    )


@router.get(
    "/{facility_id}",
    # Keep FacilityDetail as the generated-client type: web/MCP clients always
    # use the full view. The compact branch is returned as an explicit JSON
    # response and documented in the operation description.
    response_model=FacilityDetail,
    summary="Facility detail",
    description=(
        "view=full (default) returns the complete, byte-for-byte unchanged "
        "FacilityDetail. view=compact returns a twelve-key identity/location card "
        "built only from the summary projection, with `name` as an alias of "
        "`display_name`. Both views apply the same publication gate."
    ),
)
def get_facility(
    facility_id: str,
    db: Annotated[Session, Depends(get_db)],
    view: Literal["full", "compact"] = "full",
):
    facility = get_public_facility(db, facility_id)
    if view == "compact":
        compact = build_facility_compact(db, facility)
        return JSONResponse(content=compact.model_dump(mode="json"))
    return build_facility_detail(db, facility)


@router.get(
    "/{facility_id}/sources",
    response_model=list[SourceEvidence],
    summary="Source records behind a facility",
)
def get_facility_sources(facility_id: str, db: Annotated[Session, Depends(get_db)]):
    facility = get_public_facility(db, facility_id)
    return load_source_evidence(db, [facility.id]).get(facility.id, [])


@router.get(
    "/{facility_id}/assertions",
    response_model=list[AttributeAssertionOut],
    summary="Field-level source claims behind a facility",
)
def get_facility_assertions(
    facility_id: str,
    db: Annotated[Session, Depends(get_db)],
    attribute: str | None = Query(
        None, max_length=80, description="Only return claims for this canonical attribute."
    ),
    limit: int = Query(200, ge=1, le=1000),
):
    facility = get_public_facility(db, facility_id)
    return load_attribute_assertions(db, facility.id, attribute=attribute, limit=limit)


@router.get(
    "/{facility_id}/accreditations",
    response_model=list[AccreditationOut],
    summary="Dated accreditation assertions",
)
def get_facility_accreditations(facility_id: str, db: Annotated[Session, Depends(get_db)]):
    facility = get_public_facility(db, facility_id)
    rows = db.scalars(
        select(HealthAccreditation)
        .where(
            HealthAccreditation.facility_id == facility.id,
            public_source_record_condition(HealthAccreditation.source_record_id),
        )
        .order_by(HealthAccreditation.valid_until.desc().nullslast())
    ).all()
    return [
        AccreditationOut(
            id=row.id,
            authority=row.authority,
            provider_category=row.provider_category,
            benefit_package=row.benefit_package,
            accreditation_category=row.accreditation_category,
            bed_count=row.bed_count,
            sector_code=row.sector_code,
            source_status=row.source_status,
            valid_from=row.valid_from,
            valid_until=row.valid_until,
            source_as_of=row.source_as_of,
            telephone=row.telephone,
            email=row.email,
            street_address=row.street_address,
            municipality=row.municipality,
            page_reference=row.page_reference,
            source_record_id=row.source_record_id,
        )
        for row in rows
    ]


@router.get(
    "/{facility_id}/history",
    response_model=ChangeListResponse,
    summary="Canonical change timeline",
)
def get_facility_history(
    facility_id: str,
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
):
    facility = get_public_facility(db, facility_id)
    rows = db.scalars(
        select(FacilityChangeEvent)
        .where(FacilityChangeEvent.facility_id == facility.id)
        .order_by(FacilityChangeEvent.changed_at.desc())
        .limit(limit)
    ).all()
    return ChangeListResponse(
        items=[
            {
                "id": row.id,
                "facility_id": row.facility_id,
                "change_type": row.change_type,
                "attribute_name": row.attribute_name,
                "old_value": row.old_value,
                "new_value": row.new_value,
                "changed_at": row.changed_at,
                "changed_by": row.changed_by,
                "source_record_id": row.source_record_id,
            }
            for row in rows
        ]
    )


@router.get("/{facility_id}/export.csv", include_in_schema=False)
def export_facility_csv(facility_id: str, db: Annotated[Session, Depends(get_db)]):
    facility = get_public_facility(db, facility_id)
    detail = build_facility_detail(db, facility)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "id",
            "display_name",
            "facility_type",
            "ownership",
            "psgc_code",
            "latitude",
            "longitude",
            "precision",
            "synthetic",
            "updated_at",
        ]
    )
    writer.writerow(
        [
            sanitize_csv_cell(detail.id),
            sanitize_csv_cell(detail.display_name),
            sanitize_csv_cell(detail.facility_type),
            sanitize_csv_cell(detail.ownership),
            sanitize_csv_cell(detail.location.psgc_code),
            sanitize_csv_cell(detail.location.latitude),
            sanitize_csv_cell(detail.location.longitude),
            sanitize_csv_cell(detail.location.precision),
            sanitize_csv_cell(detail.is_synthetic),
            sanitize_csv_cell(detail.updated_at.isoformat()),
        ]
    )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{facility.id}.csv"'},
    )
