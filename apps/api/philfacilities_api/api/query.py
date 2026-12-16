from __future__ import annotations

from datetime import date, datetime

from philfacilities_core.db.models import (
    AdministrativeUnit,
    Agency,
    Dataset,
    Facility,
    FacilityFunction,
    FacilityLocation,
    FacilitySourceLink,
    HealthProfile,
    Release,
    SourceRecord,
)
from philfacilities_core.db.publication import (
    public_dataset_release_condition,
    public_source_record_condition,
)
from philfacilities_core.domain.taxonomy import (
    HEALTH_CAPABILITIES,
    HEALTH_CAPABILITY_DETAIL_VALUES,
)
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..services import latest_geographic_release_id, public_facility_index_filter


def _municipality_location_prefix(session: Session | None, code: str) -> str:
    """Return the location-code prefix that covers a municipality.

    Most municipalities own barangays whose codes share the city's 7-digit
    prefix. Cities directly under a region (Manila and the other NCR cities)
    have no province layer: their 10-digit code is ``<5-digit city>00000`` and
    their barangays — including Manila's districts — share only that 5-digit
    group. A province's 5-digit prefix also starts its municipalities, so the
    shorter group is only used when it is itself a complete city code.
    """

    prefix7 = code[:7]
    prefix5 = code[:5]
    if session is None:
        return prefix7
    is_region_city = session.scalar(
        select(1)
        .select_from(AdministrativeUnit)
        .where(
            AdministrativeUnit.release_id == latest_geographic_release_id(),
            AdministrativeUnit.geographic_level == "municipality",
            AdministrativeUnit.psgc_code == f"{prefix5}00000",
        )
        .limit(1)
    )
    return prefix5 if is_region_city else prefix7


def facility_conditions(
    *,
    session: Session | None = None,
    facility_type: str | None = None,
    facility_subtype: str | None = None,
    inclusion_class: str | None = None,
    ownership: str | None = None,
    ownership_type: str | None = None,
    operator_type: str | None = None,
    facility_kind: str | None = None,
    function: str | None = None,
    capability: str | None = None,
    q: str | None = None,
    psgc: str | None = None,
    region_code: str | None = None,
    province_code: str | None = None,
    municipality_code: str | None = None,
    barangay_code: str | None = None,
    source: str | None = None,
    has_coordinates: bool | None = None,
    location_precision: str | None = None,
    reference_period_start: date | None = None,
    reference_period_end: date | None = None,
    updated_since: datetime | None = None,
) -> list:
    # A reference-period match already requires a rights-cleared source release, so
    # the correlated public-source EXISTS would only add work and trigger a slow
    # nested-loop plan at national scale. Keep the stored public flag in that case.
    # Browse/map/search paths use the indexed stored publication flag. Detail
    # endpoints still re-validate live source evidence in `facility_is_public`.
    conditions = list(public_facility_index_filter())
    if (
        reference_period_start
        and reference_period_end
        and reference_period_start > reference_period_end
    ):
        raise ApiError(
            400,
            "invalid_reference_period",
            "reference_period_start must be on or before reference_period_end.",
        )
    if facility_type:
        conditions.append(Facility.facility_type == facility_type)
    if facility_subtype:
        conditions.append(Facility.facility_subtype == facility_subtype)
    if inclusion_class:
        conditions.append(Facility.inclusion_class == inclusion_class)
    if ownership:
        conditions.append(Facility.ownership == ownership)
    if ownership_type:
        conditions.append(Facility.ownership_type == ownership_type)
    if operator_type:
        conditions.append(Facility.operator_type == operator_type)
    if facility_kind:
        conditions.append(Facility.facility_kind == facility_kind)
    if function:
        conditions.append(
            exists(
                select(1)
                .select_from(FacilityFunction)
                .where(
                    FacilityFunction.facility_id == Facility.id,
                    FacilityFunction.function_code == function,
                )
                .correlate(Facility)
            )
        )
    if capability:
        # ADR 0017: presence stated by the published health profile's exact
        # source facility type. Unknown codes fail loudly instead of
        # silently returning unfiltered results.
        detail_values = HEALTH_CAPABILITY_DETAIL_VALUES.get(capability)
        if detail_values is None:
            raise ApiError(
                400,
                "invalid_capability",
                "Unknown health capability.",
                {"capabilities": list(HEALTH_CAPABILITIES)},
            )
        conditions.append(
            exists(
                select(1)
                .select_from(HealthProfile)
                .where(
                    HealthProfile.facility_id == Facility.id,
                    HealthProfile.facility_type_detail.in_(detail_values),
                    # Same gate as the detail endpoint: a profile sourced
                    # from a restricted/withdrawn release must not make a
                    # facility match (and leak) a capability it does not
                    # publicly claim.
                    public_source_record_condition(HealthProfile.source_record_id),
                )
                .correlate(Facility)
            )
        )
    if q and q.strip():
        from ..services import facility_search_condition

        conditions.append(facility_search_condition(q))
    if updated_since:
        conditions.append(Facility.updated_at >= updated_since)

    # PSGC codes are hierarchical but zero-padded, so a region code is not a literal
    # prefix of its provinces/municipalities/barangays. Match against the meaningful
    # prefix for the requested level instead.
    geography_filters = [
        (psgc, None),
        (region_code, 2),
        (province_code, 5),
        (barangay_code, None),
    ]
    for code, prefix_length in geography_filters:
        if code:
            prefix = code[:prefix_length] if prefix_length else code
            conditions.append(
                exists(
                    select(1)
                    .select_from(FacilityLocation)
                    .where(
                        FacilityLocation.facility_id == Facility.id,
                        FacilityLocation.is_current.is_(True),
                        FacilityLocation.psgc_code.startswith(prefix),
                    )
                    # The map query joins FacilityLocation outside this subquery; without
                    # an explicit correlation target SQLAlchemy removes the subquery FROM
                    # and raises "no FROM clauses due to auto-correlation".
                    .correlate(Facility)
                )
            )
    if municipality_code:
        prefix = _municipality_location_prefix(session, municipality_code)
        conditions.append(
            exists(
                select(1)
                .select_from(FacilityLocation)
                .where(
                    FacilityLocation.facility_id == Facility.id,
                    FacilityLocation.is_current.is_(True),
                    FacilityLocation.psgc_code.startswith(prefix),
                )
                .correlate(Facility)
            )
        )

    if source:
        source_exists = exists(
            select(1)
            .select_from(FacilitySourceLink)
            .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
            .join(Release, SourceRecord.release_id == Release.id)
            .join(Dataset, Release.dataset_id == Dataset.id)
            .join(Agency, Dataset.agency_id == Agency.id)
            .where(
                FacilitySourceLink.facility_id == Facility.id,
                Agency.short_code == source.lower(),
            )
            .correlate(Facility)
        )
        conditions.append(source_exists)

    if reference_period_start or reference_period_end:
        # Match a facility when at least one of its rights-cleared source releases
        # overlaps the requested interval. A release with no recorded boundary cannot
        # be proven to fall inside the interval, so it does not match.
        period_conditions = [public_dataset_release_condition()]
        if reference_period_start:
            period_conditions.append(Release.reference_period_end >= reference_period_start)
        if reference_period_end:
            period_conditions.append(Release.reference_period_start <= reference_period_end)
        conditions.append(
            Facility.id.in_(
                select(FacilitySourceLink.facility_id)
                .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
                .join(Release, SourceRecord.release_id == Release.id)
                .join(Dataset, Release.dataset_id == Dataset.id)
                .where(*period_conditions)
            )
        )

    if has_coordinates is not None:
        coord_condition = (
            FacilityLocation.facility_id == Facility.id,
            FacilityLocation.is_current.is_(True),
            FacilityLocation.latitude.is_not(None),
            FacilityLocation.longitude.is_not(None),
        )
        if has_coordinates:
            conditions.append(
                exists(
                    select(1)
                    .select_from(FacilityLocation)
                    .where(*coord_condition)
                    .correlate(Facility)
                )
            )
        else:
            conditions.append(
                ~exists(
                    select(1)
                    .select_from(FacilityLocation)
                    .where(*coord_condition)
                    .correlate(Facility)
                )
            )

    if location_precision:
        conditions.append(
            exists(
                select(1)
                .select_from(FacilityLocation)
                .where(
                    FacilityLocation.facility_id == Facility.id,
                    FacilityLocation.is_current.is_(True),
                    FacilityLocation.precision == location_precision,
                )
                .correlate(Facility)
            )
        )
    return conditions
