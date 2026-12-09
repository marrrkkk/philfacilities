"""Refs loading for facility aggregation.

Extracted from ``aggregation``: loading the public facility/source rows into
``_Ref`` snapshots (``_load_refs`` with its structured DepEd school-admin
lookup), generic display-name detection, the identifier/address attachment
pass (``_attach_identifiers``), and the ``_chunks`` IN-list batching helper.
``aggregation`` re-exports every name here so existing imports from that
module keep working unchanged. This module depends on ``aggregation_admin``
for PSGC resolution and on ``aggregation_evidence`` for the ``_Ref`` snapshot
and identifier constants.
"""

from __future__ import annotations

import uuid
from collections import defaultdict

from philfacilities_core.db.models import (
    Agency,
    AttributeAssertion,
    Dataset,
    Facility,
    FacilitySourceLink,
    HealthProfile,
    Release,
    SchoolProfile,
    SourceRecord,
    UtilityProfile,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.identity import (
    deped_prefixed_school_id,
    facility_name_key,
    normalize_name,
    psgc_barangay_code,
    psgc_city_code,
    school_name_key,
)
from philfacilities_ingest.domain.matching import (
    _current_locations,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _AdminIndex,
    _city_from_address,
    _resolve_barangay_code,
    _resolve_city_code,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    INSTITUTION_MAP_AMENITIES,
    OSM_EDUCATION_DATASET,
    _Ref,
)


def _load_structured_school_admin(
    session: Session,
    facility_ids: list[uuid.UUID],
) -> dict[uuid.UUID, tuple[str | None, str | None, str | None, str | None]]:
    """Load DepEd municipality/division/region/barangay text for facilities.

    The EBEIS masterlist location only carries a free-text address. Its detail
    release publishes the administrative names as separate fields, which is the
    evidence needed to resolve a DepEd-only facility to a PSGC city and
    barangay. Values are used only for matching and are never written back to
    the canonical location.
    """

    result: dict[uuid.UUID, tuple[str | None, str | None, str | None, str | None]] = {}
    if not facility_ids:
        return result
    payload = SourceRecord.raw_payload
    for chunk in _chunks(facility_ids):
        rows = session.execute(
            select(
                FacilitySourceLink.facility_id,
                payload["municipality"].astext,
                payload["division"].astext,
                payload["region"].astext,
                payload["barangay"].astext,
            )
            .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
            .join(Release, SourceRecord.release_id == Release.id)
            .join(Dataset, Release.dataset_id == Dataset.id)
            .where(
                Dataset.slug == "deped-masterlist-sy2020-2021-detail",
                FacilitySourceLink.facility_id.in_(chunk),
            )
            .order_by(Release.retrieved_at.desc())
        ).all()
        for facility_id, municipality, division, region, barangay in rows:
            actual = facility_id
            if actual in result:
                continue
            result[actual] = (municipality, division, region, barangay)
    return result


def _load_refs(
    session: Session,
    admin: _AdminIndex,
    *,
    include_synthetic: bool,
    facility_type: str | None = None,
    facility_ids: set[uuid.UUID] | None = None,
) -> dict[uuid.UUID, _Ref]:
    query = (
        select(
            FacilitySourceLink.facility_id,
            FacilitySourceLink.source_record_id,
            Agency.short_code,
            Dataset.slug,
            Dataset.authority_level,
            Facility,
        )
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .join(Facility, FacilitySourceLink.facility_id == Facility.id)
        .where(
            Facility.publication_status == "public",
            Facility.record_status != "merged",
        )
        .order_by(Release.retrieved_at.desc(), FacilitySourceLink.created_at.desc())
    )
    if facility_type is not None:
        query = query.where(Facility.facility_type == facility_type)
    if facility_ids is not None:
        query = query.where(Facility.id.in_(facility_ids))
    rows = session.execute(query).all()
    locations = _current_locations(
        session,
        facility_type=facility_type,
        facility_ids=facility_ids,
    )
    refs: dict[uuid.UUID, _Ref] = {}
    for _facility_id, record_id, agency_code, dataset_slug, authority_level, facility in rows:
        if facility.is_synthetic and not include_synthetic:
            continue
        location = locations.get(facility.id)
        if location is None:
            continue
        if facility.id not in refs:
            name_key = (
                school_name_key(facility.display_name)
                if facility.facility_type == "school"
                else facility_name_key(facility.display_name)
            )
            refs[facility.id] = _Ref(
                facility=facility,
                location=location,
                name_key=name_key,
                token_key=" ".join(sorted(name_key.split())),
                specific=len(name_key) >= 12 and len(name_key.split()) >= 2,
                generic=normalize_name(facility.display_name) in _GENERIC_DISPLAY_NAMES,
                city_code=psgc_city_code(location.psgc_code)
                or psgc_city_code(_city_from_address(location.address_text, admin)),
                barangay_code=psgc_barangay_code(location.psgc_code),
            )
        ref = refs[facility.id]
        ref.agency_codes.add(agency_code)
        ref.dataset_slugs.add(dataset_slug)
        ref.official = ref.official or authority_level == "official"
        ref.links.append((record_id, agency_code, dataset_slug, authority_level))
        if ref.city_code and not ref.city_name:
            ref.city_name = admin.city_names.get(f"{ref.city_code}000")
        if ref.barangay_code and not ref.barangay_name:
            ref.barangay_name = admin.barangay_names.get(ref.barangay_code)
    unresolved = [
        facility_id
        for facility_id, ref in refs.items()
        if not ref.city_code or (ref.city_code and not ref.barangay_code)
    ]
    city_cache: dict[tuple[str | None, str | None, str | None], str | None] = {}
    barangay_cache: dict[tuple[str | None, str | None], str | None] = {}
    for facility_id, (
        municipality,
        division,
        region,
        barangay,
    ) in _load_structured_school_admin(session, unresolved).items():
        ref = refs.get(facility_id)
        if ref is None:
            continue
        if not ref.city_code:
            city_key = (municipality, division, region)
            if city_key not in city_cache:
                city_cache[city_key] = _resolve_city_code(
                    admin, municipality=municipality, division=division, region=region
                )
            city_code = city_cache[city_key]
            if city_code:
                ref.city_code = psgc_city_code(city_code)
                ref.city_code_derived = True
                ref.city_name = ref.city_name or admin.city_names.get(city_code)
        if not ref.barangay_code and ref.city_code:
            barangay_key = (barangay, ref.city_code)
            if barangay_key not in barangay_cache:
                barangay_cache[barangay_key] = _resolve_barangay_code(
                    admin, barangay, f"{ref.city_code}000"
                )
            barangay_code = barangay_cache[barangay_key]
            if barangay_code:
                ref.barangay_code = barangay_code
                ref.barangay_code_derived = True
                ref.barangay_name = ref.barangay_name or admin.barangay_names.get(barangay_code)
    return refs


_GENERIC_DISPLAY_NAMES = frozenset(
    {
        "barangay health station",
        "health center",
        "health centre",
        "rural health unit",
        "birthing center",
        "birthing home",
        "public market",
        "barangay hall",
        "day care center",
        "daycare center",
        "elementary school",
        "high school",
        "national high school",
        "public school",
        "police station",
        "fire station",
        "post office",
        "multi purpose hall",
        "covered court",
        "gymnasium",
        "plaza",
        "terminal",
        "port",
        "airport",
        "hospital",
        "clinic",
        "school",
    }
)


def _chunks(values: list[uuid.UUID], size: int = 10_000) -> list[list[uuid.UUID]]:
    """Split an IN-list into driver-safe parameter batches."""

    return [values[index : index + size] for index in range(0, len(values), size)]


def _attach_identifiers(session: Session, refs: dict[uuid.UUID, _Ref]) -> None:
    facility_ids = list(refs)
    if not facility_ids:
        return
    deped = defaultdict(set)
    for chunk in _chunks(facility_ids):
        for facility_id, school_id in session.execute(
            select(SchoolProfile.facility_id, SchoolProfile.deped_school_id).where(
                SchoolProfile.facility_id.in_(chunk),
                SchoolProfile.deped_school_id.is_not(None),
            )
        ).all():
            deped[facility_id].add(deped_prefixed_school_id(school_id) or school_id)
    doh = defaultdict(set)
    for chunk in _chunks(facility_ids):
        for facility_id, doh_id in session.execute(
            select(HealthProfile.facility_id, HealthProfile.doh_facility_id).where(
                HealthProfile.facility_id.in_(chunk),
                HealthProfile.doh_facility_id.is_not(None),
            )
        ).all():
            doh[facility_id].add(doh_id)
    doe = defaultdict(set)
    for chunk in _chunks(facility_ids):
        for facility_id, doe_id in session.execute(
            select(UtilityProfile.facility_id, UtilityProfile.doe_facility_code).where(
                UtilityProfile.facility_id.in_(chunk),
                UtilityProfile.doe_facility_code.is_not(None),
            )
        ).all():
            doe[facility_id].add(doe_id)
    education_ids = [
        facility_id
        for facility_id, ref in refs.items()
        if OSM_EDUCATION_DATASET in ref.dataset_slugs
    ]
    education_amenities: dict[uuid.UUID, set[str]] = defaultdict(set)
    for chunk in _chunks(education_ids):
        for facility_id, raw_payload in session.execute(
            select(FacilitySourceLink.facility_id, SourceRecord.raw_payload)
            .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
            .join(Release, SourceRecord.release_id == Release.id)
            .join(Dataset, Release.dataset_id == Dataset.id)
            .where(
                FacilitySourceLink.facility_id.in_(chunk),
                Dataset.slug == OSM_EDUCATION_DATASET,
            )
        ).all():
            if not isinstance(raw_payload, dict):
                continue
            amenity = str(raw_payload.get("amenity") or "").split(";", 1)[0].strip().casefold()
            if amenity:
                education_amenities[facility_id].add(amenity)
    addresses: dict[uuid.UUID, list[str]] = defaultdict(list)
    for chunk in _chunks(facility_ids):
        for facility_id, raw_value, normalized_value in session.execute(
            select(
                AttributeAssertion.facility_id,
                AttributeAssertion.raw_value,
                AttributeAssertion.normalized_value,
            ).where(
                AttributeAssertion.facility_id.in_(chunk),
                AttributeAssertion.attribute_name == "location.address_text",
            )
        ).all():
            value = raw_value or normalized_value
            if value and value not in addresses[facility_id]:
                addresses[facility_id].append(value)
    for facility_id, ref in refs.items():
        ref.deped_ids = deped.get(facility_id, set())
        ref.doh_ids = doh.get(facility_id, set())
        ref.doe_ids = doe.get(facility_id, set())
        ref.address_claims = addresses.get(facility_id, [])
        ref.institution_map_feature = bool(
            education_amenities.get(facility_id, set()) & INSTITUTION_MAP_AMENITIES
        )
