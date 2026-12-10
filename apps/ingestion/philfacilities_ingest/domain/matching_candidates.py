"""Candidate generation for cross-source identity matching.

Extracted from ``matching``: ``_FacilityRef``, ``enqueue_match_candidate``,
``_current_location``/``_current_locations``,
``enqueue_cross_source_candidates``, ``generate_match_candidates``, and
``generate_geo_match_candidates``. ``matching`` re-exports every name here so
existing imports keep working unchanged, with object identity preserved.
Depends on ``matching_scoring`` for keys, confidence, and snapshots.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityLocation,
    FacilitySourceLink,
    MatchCandidate,
    Release,
    SourceRecord,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.identity import normalize_name
from philfacilities_ingest.domain.matching_scoring import (
    ALGORITHM_VERSION,
    GENERIC_FACILITY_NAMES,
    GEO_MATCH_METHOD,
    MATCH_METHOD,
    PENDING,
    MatchingError,
    _confidence,
    _distance_m,
    _facility_snapshot,
    _geo_confidence,
    _is_official_dataset,
    _name_is_specific,
    _subtypes_compatible,
    candidate_key,
)


@dataclass
class _FacilityRef:
    facility: Facility
    location: FacilityLocation
    agency_codes: set[str] = field(default_factory=set)
    dataset_slugs: set[str] = field(default_factory=set)
    links: list[tuple[FacilitySourceLink, SourceRecord, Agency, Release]] = field(
        default_factory=list
    )

    def link_for_other_agency(self, other_codes: set[str]) -> tuple | None:
        for link, record, agency, release in self.links:
            if other_codes and agency.short_code in other_codes:
                continue
            return link, record, agency, release
        return None


def enqueue_match_candidate(
    session: Session,
    *,
    source_record: SourceRecord,
    source_facility: Facility,
    candidate_facility: Facility,
    source_agency_code: str | None,
    candidate_agency_code: str | None,
    source_location: FacilityLocation | None,
    candidate_location: FacilityLocation | None,
) -> tuple[MatchCandidate | None, bool]:
    """Create one pending candidate row, or return the existing row for this pair."""

    if source_facility.id == candidate_facility.id:
        raise MatchingError("A facility cannot be a match candidate for itself.")
    if source_facility.facility_type != candidate_facility.facility_type:
        raise MatchingError("Facilities with incompatible types cannot be matched.")
    if not _subtypes_compatible(source_facility, candidate_facility):
        return None, False

    key = candidate_key(source_record.id, candidate_facility.id)
    existing = session.scalars(
        select(MatchCandidate).where(MatchCandidate.candidate_key == key)
    ).first()
    if existing is not None:
        return existing, False

    if not session.scalar(
        select(FacilitySourceLink.id).where(
            FacilitySourceLink.facility_id == source_facility.id,
            FacilitySourceLink.source_record_id == source_record.id,
        )
    ):
        raise MatchingError("The source record is not linked to the source facility.")

    confidence, distance, address_match = _confidence(source_location, candidate_location)
    evidence = {
        "reason": (
            "Exact normalized name, same current PSGC unit, compatible facility type, "
            "and a different source agency."
        ),
        "algorithm": MATCH_METHOD,
        "algorithm_version": ALGORITHM_VERSION,
        "normalized_name": normalize_name(source_facility.display_name),
        "psgc_code": source_location.psgc_code if source_location else None,
        "facility_type": source_facility.facility_type,
        "source_agency_code": source_agency_code,
        "candidate_agency_code": candidate_agency_code,
        "address_match": address_match,
        "distance_m": round(distance, 1) if distance is not None else None,
        "source_location_precision": source_location.precision if source_location else None,
        "candidate_location_precision": (
            candidate_location.precision if candidate_location else None
        ),
        "source_facility_snapshot": _facility_snapshot(source_facility),
        "candidate_facility_snapshot": _facility_snapshot(candidate_facility),
        "subtype_compatible": _subtypes_compatible(source_facility, candidate_facility),
    }
    candidate = MatchCandidate(
        candidate_key=key,
        source_record_id=source_record.id,
        source_facility_id=source_facility.id,
        candidate_facility_id=candidate_facility.id,
        source_agency_code=source_agency_code,
        candidate_agency_code=candidate_agency_code,
        match_method=MATCH_METHOD,
        algorithm_version=ALGORITHM_VERSION,
        match_confidence=confidence,
        match_status=PENDING,
        evidence=evidence,
    )
    session.add(candidate)
    session.flush()
    return candidate, True


def _current_location(session: Session, facility_id: uuid.UUID) -> FacilityLocation | None:
    return session.scalars(
        select(FacilityLocation).where(
            FacilityLocation.facility_id == facility_id,
            FacilityLocation.is_current.is_(True),
        )
    ).first()


def _current_locations(
    session: Session,
    *,
    facility_type: str | None = None,
    facility_ids: set[uuid.UUID] | None = None,
) -> dict[uuid.UUID, FacilityLocation]:
    """Load current locations once instead of querying per facility."""

    query = select(FacilityLocation).where(FacilityLocation.is_current.is_(True))
    if facility_type is not None:
        query = query.join(Facility, Facility.id == FacilityLocation.facility_id).where(
            Facility.facility_type == facility_type
        )
    if facility_ids is not None:
        query = query.where(FacilityLocation.facility_id.in_(facility_ids))
    locations: dict[uuid.UUID, FacilityLocation] = {}
    for location in session.scalars(
        query.order_by(FacilityLocation.facility_id, FacilityLocation.created_at)
    ):
        locations.setdefault(location.facility_id, location)
    return locations


def enqueue_cross_source_candidates(
    session: Session,
    *,
    source_record: SourceRecord,
    source_facility: Facility,
    source_agency: Agency,
    source_location: FacilityLocation | None = None,
) -> list[MatchCandidate]:
    """Queue candidates discovered while ingesting a source record."""

    location = source_location or _current_location(session, source_facility.id)
    if location is None or not location.psgc_code or not source_facility.display_name:
        return []
    normalized = normalize_name(source_facility.display_name)
    rows = session.execute(
        select(Facility, FacilityLocation, Agency.short_code)
        .select_from(Facility)
        .join(FacilityLocation, FacilityLocation.facility_id == Facility.id)
        .join(FacilitySourceLink, FacilitySourceLink.facility_id == Facility.id)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .where(
            Facility.id != source_facility.id,
            Facility.publication_status == "public",
            Facility.facility_type == source_facility.facility_type,
            FacilityLocation.is_current.is_(True),
            FacilityLocation.psgc_code == location.psgc_code,
            Agency.id != source_agency.id,
        )
    ).all()
    created: list[MatchCandidate] = []
    seen: dict[uuid.UUID, tuple[Facility, FacilityLocation, str]] = {}
    for facility, candidate_location, agency_code in rows:
        if normalize_name(facility.display_name) != normalized:
            continue
        seen.setdefault(facility.id, (facility, candidate_location, agency_code))
    for facility, candidate_location, agency_code in seen.values():
        candidate, was_created = enqueue_match_candidate(
            session,
            source_record=source_record,
            source_facility=source_facility,
            candidate_facility=facility,
            source_agency_code=source_agency.short_code,
            candidate_agency_code=agency_code,
            source_location=location,
            candidate_location=candidate_location,
        )
        if candidate is not None and was_created:
            created.append(candidate)
    return created


def generate_match_candidates(
    session: Session, *, facility_type: str | None = None
) -> dict[str, int]:
    """Scan existing source links and queue deterministic cross-agency duplicates.

    ``facility_type`` limits the scan to one category so a national registry can
    be processed in bounded passes instead of loading every link at once.
    """

    conditions = [Facility.publication_status == "public"]
    if facility_type is not None:
        conditions.append(Facility.facility_type == facility_type)
    rows = session.execute(
        select(FacilitySourceLink, SourceRecord, Agency, Release, Facility)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .join(Facility, FacilitySourceLink.facility_id == Facility.id)
        .where(*conditions)
        .order_by(Release.retrieved_at.desc(), FacilitySourceLink.created_at.desc())
    ).all()
    refs: dict[uuid.UUID, _FacilityRef] = {}
    locations = _current_locations(session)
    for link, record, agency, release, facility in rows:
        ref = refs.get(facility.id)
        if ref is None:
            location = locations.get(facility.id)
            if location is None or not location.psgc_code:
                continue
            ref = _FacilityRef(facility=facility, location=location)
            refs[facility.id] = ref
        ref.agency_codes.add(agency.short_code)
        ref.links.append((link, record, agency, release))

    groups: dict[tuple[str, str, str], list[_FacilityRef]] = defaultdict(list)
    for ref in refs.values():
        key = (
            ref.location.psgc_code or "",
            ref.facility.facility_type,
            normalize_name(ref.facility.display_name),
        )
        if key[0] and key[2]:
            groups[key].append(ref)

    stats = {
        "facilities_scanned": len(refs),
        "groups_considered": 0,
        "pairs_considered": 0,
        "created": 0,
        "existing": 0,
        "skipped_same_agency": 0,
        "skipped_subtype": 0,
    }
    for refs_in_group in groups.values():
        if len(refs_in_group) < 2:
            continue
        stats["groups_considered"] += 1
        ordered = sorted(
            refs_in_group,
            key=lambda ref: (ref.facility.created_at, str(ref.facility.id)),
        )
        for index, older in enumerate(ordered):
            for newer in ordered[index + 1 :]:
                if older.agency_codes == newer.agency_codes and len(older.agency_codes) == 1:
                    stats["skipped_same_agency"] += 1
                    continue
                if not _subtypes_compatible(newer.facility, older.facility):
                    stats["skipped_subtype"] += 1
                    continue
                chosen = newer.link_for_other_agency(older.agency_codes)
                if chosen is None:
                    stats["skipped_same_agency"] += 1
                    continue
                _link, record, agency, _release = chosen
                stats["pairs_considered"] += 1
                candidate, was_created = enqueue_match_candidate(
                    session,
                    source_record=record,
                    source_facility=newer.facility,
                    candidate_facility=older.facility,
                    source_agency_code=agency.short_code,
                    candidate_agency_code=next(
                        code for code in sorted(older.agency_codes) if code != agency.short_code
                    ),
                    source_location=newer.location,
                    candidate_location=older.location,
                )
                if candidate is None:
                    stats["skipped_subtype"] += 1
                elif was_created:
                    stats["created"] += 1
                else:
                    stats["existing"] += 1
    return stats


def generate_geo_match_candidates(
    session: Session,
    *,
    max_distance_m: float = 50.0,
) -> dict[str, int]:
    """Queue cross-source facilities with the same name and near-identical points.

    This complements the PSGC-based matcher for sources such as OpenStreetMap
    that carry coordinates but no PSGC code. A candidate is proposed only when
    the normalized name is specific (not a generic "health center" label), the
    facility type matches, the agencies differ, and the points are within
    ``max_distance_m``. Ambiguous names and larger distances are not queued.
    """

    rows = session.execute(
        select(FacilitySourceLink, SourceRecord, Agency, Release, Facility, Dataset)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .join(Facility, FacilitySourceLink.facility_id == Facility.id)
        .where(Facility.publication_status == "public")
    ).all()
    locations = _current_locations(session)
    refs: dict[uuid.UUID, _FacilityRef] = {}
    for link, record, agency, release, facility, dataset in rows:
        location = locations.get(facility.id)
        if location is None:
            continue
        if location.latitude is None or location.longitude is None:
            continue
        ref = refs.get(facility.id)
        if ref is None:
            ref = _FacilityRef(facility=facility, location=location)
            refs[facility.id] = ref
        ref.agency_codes.add(agency.short_code)
        ref.links.append((link, record, agency, release))
        ref.dataset_slugs.add(dataset.slug)

    groups: dict[tuple[str, str], list[_FacilityRef]] = defaultdict(list)
    stats = {
        "facilities_scanned": len(refs),
        "groups_considered": 0,
        "pairs_considered": 0,
        "created": 0,
        "existing": 0,
        "skipped_same_agency": 0,
        "skipped_distance": 0,
        "skipped_generic": 0,
        "skipped_subtype": 0,
    }
    for ref in refs.values():
        normalized = normalize_name(ref.facility.display_name)
        if normalized:
            groups[(ref.facility.facility_type, normalized)].append(ref)

    for (facility_type, normalized), group in groups.items():
        if len(group) < 2:
            continue
        if normalized in GENERIC_FACILITY_NAMES or not _name_is_specific(
            group[0].facility.display_name
        ):
            stats["skipped_generic"] += len(group)
            continue
        stats["groups_considered"] += 1
        ordered = sorted(
            group,
            key=lambda ref: (ref.facility.created_at, str(ref.facility.id)),
        )
        for index, older in enumerate(ordered):
            for newer in ordered[index + 1 :]:
                if older.agency_codes == newer.agency_codes and len(older.agency_codes) == 1:
                    stats["skipped_same_agency"] += 1
                    continue
                if not _subtypes_compatible(newer.facility, older.facility):
                    stats["skipped_subtype"] += 1
                    continue
                distance = _distance_m(newer.location, older.location)
                if distance is None or distance > max_distance_m:
                    stats["skipped_distance"] += 1
                    continue
                newer_official = _is_official_dataset(newer.dataset_slugs)
                older_official = _is_official_dataset(older.dataset_slugs)
                if newer_official and not older_official:
                    candidate, source = newer, older
                elif older_official and not newer_official:
                    candidate, source = older, newer
                else:
                    candidate, source = older, newer
                chosen = source.link_for_other_agency(candidate.agency_codes)
                if chosen is None:
                    stats["skipped_same_agency"] += 1
                    continue
                _link, record, agency, _release = chosen
                confidence = _geo_confidence(
                    distance,
                    official_side=newer_official or older_official,
                )
                stats["pairs_considered"] += 1
                key = candidate_key(
                    record.id,
                    candidate.facility.id,
                    method=GEO_MATCH_METHOD,
                )
                existing = session.scalars(
                    select(MatchCandidate).where(MatchCandidate.candidate_key == key)
                ).first()
                if existing is not None:
                    stats["existing"] += 1
                    continue
                evidence = {
                    "reason": (
                        "Exact normalized name, same facility type, different source "
                        f"agency, and points {distance:.1f} m apart."
                    ),
                    "algorithm": GEO_MATCH_METHOD,
                    "algorithm_version": ALGORITHM_VERSION,
                    "normalized_name": normalized,
                    "facility_type": facility_type,
                    "source_agency_code": agency.short_code,
                    "candidate_agency_code": next(
                        code for code in sorted(candidate.agency_codes) if code != agency.short_code
                    ),
                    "address_match": False,
                    "distance_m": round(distance, 1),
                    "psgc_code": source.location.psgc_code or candidate.location.psgc_code,
                    "source_location_precision": source.location.precision,
                    "candidate_location_precision": candidate.location.precision,
                    "source_datasets": sorted(source.dataset_slugs),
                    "candidate_datasets": sorted(candidate.dataset_slugs),
                    "source_facility_snapshot": _facility_snapshot(source.facility),
                    "candidate_facility_snapshot": _facility_snapshot(candidate.facility),
                    "subtype_compatible": True,
                    "name_specific": True,
                    "official_side": newer_official or older_official,
                }
                session.add(
                    MatchCandidate(
                        candidate_key=key,
                        source_record_id=record.id,
                        source_facility_id=source.facility.id,
                        candidate_facility_id=candidate.facility.id,
                        source_agency_code=agency.short_code,
                        candidate_agency_code=evidence["candidate_agency_code"],
                        match_method=GEO_MATCH_METHOD,
                        algorithm_version=ALGORITHM_VERSION,
                        match_confidence=confidence,
                        match_status=PENDING,
                        evidence=evidence,
                    )
                )
                session.flush()
                stats["created"] += 1
    return stats
