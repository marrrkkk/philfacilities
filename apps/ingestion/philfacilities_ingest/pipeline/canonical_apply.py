"""Apply-candidate sub-steps extracted from ``canonical._apply_candidate``.

Each helper is one verbatim block of the original function, in the original
order: candidate identity/DOH resolution, parent resolution, facility
create-or-update, source-link upsert, location sync, facility functions,
typed school/health/utility profiles, health licenses/accreditations, and
the parent relationship. ``canonical._apply_candidate`` keeps the guard
blocks (ambiguous DOH code, exclusion, link-only, assertion seeding, sector
ownership, cross-source flagging) and calls these helpers in sequence.
Helpers take every value they use as an explicit parameter; bulk staging
stays in ``canonical_flush`` and assertion/identity primitives in
``canonical_identity``.
"""

from __future__ import annotations

import uuid
from datetime import UTC as UTC
from datetime import date
from datetime import datetime as datetime
from decimal import Decimal

from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityLocation,
    FacilitySourceLink,
    QualityIssue,
    Release,
    SourceRecord,
)
from philfacilities_core.db.models import (
    FacilityChangeEvent as FacilityChangeEvent,
)
from philfacilities_core.db.models import (
    FacilityFunction as FacilityFunction,
)
from philfacilities_core.db.models import (
    HealthAccreditation as HealthAccreditation,
)
from philfacilities_core.db.models import (
    HealthLicense as HealthLicense,
)
from philfacilities_core.db.models import (
    HealthProfile as HealthProfile,
)
from philfacilities_core.db.models import (
    SchoolProfile as SchoolProfile,
)
from philfacilities_core.db.models import (
    UtilityProfile as UtilityProfile,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest import native as native
from philfacilities_ingest.contracts import (
    FacilityCandidate,
    FacilityRef,
)
from philfacilities_ingest.domain.identity import (
    normalize_display_name as normalize_display_name,
)
from philfacilities_ingest.pipeline.canonical_apply_blocks import (
    _create_new_facility as _create_new_facility,
)
from philfacilities_ingest.pipeline.canonical_apply_blocks import (
    _insert_location_row as _insert_location_row,
)
from philfacilities_ingest.pipeline.canonical_apply_blocks import (
    _location_precedence as _location_precedence,
)
from philfacilities_ingest.pipeline.canonical_apply_blocks import (
    _queue_created_facility as _queue_created_facility,
)
from philfacilities_ingest.pipeline.canonical_apply_blocks import (
    _record_location_claim as _record_location_claim,
)
from philfacilities_ingest.pipeline.canonical_apply_blocks import (
    _resolve_current_location as _resolve_current_location,
)
from philfacilities_ingest.pipeline.canonical_apply_blocks import (
    _update_facility_in_place as _update_facility_in_place,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_FACILITIES_KEY as PENDING_FACILITIES_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_LINKS_KEY,
    _sync_queued_location,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_LOCATIONS_KEY as PENDING_LOCATIONS_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    QUEUED_FACILITIES_KEY as QUEUED_FACILITIES_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    QUEUED_LOCATIONS_KEY as QUEUED_LOCATIONS_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _queue_domain_profile as _queue_domain_profile,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _sync_queued_domain as _sync_queued_domain,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _add_assertion as _add_assertion,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _find_facility_by_ref,
    _find_facility_for_entity,
    _upsert_parent_relationship,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _is_unset as _is_unset,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _new_slug as _new_slug,
)
from philfacilities_ingest.pipeline.canonical_profiles import (
    _apply_facility_functions as _apply_facility_functions,
)
from philfacilities_ingest.pipeline.canonical_profiles import (
    _apply_health_profile as _apply_health_profile,
)
from philfacilities_ingest.pipeline.canonical_profiles import (
    _apply_health_regulatory_rows as _apply_health_regulatory_rows,
)
from philfacilities_ingest.pipeline.canonical_profiles import (
    _apply_school_profile as _apply_school_profile,
)
from philfacilities_ingest.pipeline.canonical_profiles import (
    _apply_utility_profile as _apply_utility_profile,
)
from philfacilities_ingest.pipeline.release_rollback import (
    FacilityUpdatePrefetch,
)
from philfacilities_ingest.pipeline.release_rollback import (
    capture_facility_snapshot as capture_facility_snapshot,
)
from philfacilities_ingest.pipeline.stats import (
    IngestStats,
)


def _resolve_candidate_facility(
    session: Session,
    *,
    candidate: FacilityCandidate,
    agency: Agency,
    entity_id: str,
    facility_by_entity: dict[str, uuid.UUID | Facility] | None,
    facility_by_doh_id: dict[str, uuid.UUID | None] | None,
) -> tuple[Facility | None, FacilityRef | None, bool, bool]:
    facility = _find_facility_for_entity(
        session, agency.id, entity_id, facility_by_entity=facility_by_entity
    )
    matched_link_ref: FacilityRef | None = None
    if facility is None:
        for ref in candidate.link_refs:
            facility = _find_facility_by_ref(
                session,
                ref,
                current_agency=agency,
                facility_by_entity=facility_by_entity,
            )
            if facility is not None:
                matched_link_ref = ref
                break
    ambiguous_doh_code = False
    matched_by_doh_facility_code = False
    if (
        facility is None
        and facility_by_doh_id is not None
        and candidate.health is not None
        and candidate.health.doh_facility_id
    ):
        # The DOH facility code is a stable cross-source identifier. The NHA
        # health-facility layer already stores it on the health profile, so a
        # second official DOH source must link to that facility rather than
        # creating a duplicate. A code already mapped to more than one facility
        # is ambiguous and must not create a third one.
        code = candidate.health.doh_facility_id
        if code in facility_by_doh_id:
            facility_id = facility_by_doh_id[code]
            ambiguous_doh_code = facility_id is None
            if facility_id is not None:
                facility = session.get(Facility, facility_id)
                if facility is None:
                    ambiguous_doh_code = True
            matched_by_doh_facility_code = facility is not None
    return facility, matched_link_ref, ambiguous_doh_code, matched_by_doh_facility_code


def _resolve_parent_facility(
    session: Session,
    *,
    candidate: FacilityCandidate,
    agency: Agency,
    facility_by_entity: dict[str, uuid.UUID | Facility] | None,
    record: SourceRecord,
    release: Release,
    stats: IngestStats,
) -> tuple[Facility | None, bool]:
    parent_facility: Facility | None = None
    if candidate.parent is not None:
        parent_ref = FacilityRef(
            agency_code=candidate.parent.agency_code,
            source_entity_id=candidate.parent.source_entity_id,
            display_name=candidate.parent.display_name,
        )
        parent_facility = _find_facility_by_ref(
            session,
            parent_ref,
            current_agency=agency,
            facility_by_entity=facility_by_entity,
        )
        if parent_facility is None:
            # A campus unit without its parent would be an orphan claim. Keep
            # the source record as evidence and create no child facility.
            session.add(
                QualityIssue(
                    source_record_id=record.id,
                    release_id=release.id,
                    issue_code="unresolved_parent_facility",
                    severity="error",
                    message=(
                        "The candidate's parent facility could not be resolved by its "
                        "exact crosswalk; no child facility was created or changed."
                    ),
                    details={
                        "parent_agency_code": candidate.parent.agency_code,
                        "parent_source_entity_id": candidate.parent.source_entity_id,
                        "parent_display_name": candidate.parent.display_name,
                    },
                    status="open",
                )
            )
            stats["unresolved"] += 1
            return None, True
    return parent_facility, False


def _create_or_update_facility(
    session: Session,
    *,
    facility: Facility | None,
    candidate: FacilityCandidate,
    record: SourceRecord,
    release: Release,
    dataset: Dataset,
    entity_id: str,
    inclusion_class: str,
    can_be_public: bool,
    protect_public: bool,
    bulk_facilities: bool,
    used_slugs: set[str] | None,
    new_facilities: list[Facility] | None,
    facility_by_entity: dict[str, uuid.UUID | Facility] | None,
    parser_version: str,
    stats: IngestStats,
    update_prefetch: FacilityUpdatePrefetch | None,
) -> tuple[Facility | None, bool]:
    if facility is None:
        facility = _create_new_facility(
            session,
            candidate=candidate,
            record=record,
            release=release,
            dataset=dataset,
            entity_id=entity_id,
            inclusion_class=inclusion_class,
            can_be_public=can_be_public,
            bulk_facilities=bulk_facilities,
            used_slugs=used_slugs,
            new_facilities=new_facilities,
            facility_by_entity=facility_by_entity,
            parser_version=parser_version,
            stats=stats,
            update_prefetch=update_prefetch,
        )
        return facility, facility is not None
    _update_facility_in_place(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        release=release,
        inclusion_class=inclusion_class,
        can_be_public=can_be_public,
        protect_public=protect_public,
        parser_version=parser_version,
        stats=stats,
        update_prefetch=update_prefetch,
    )
    return facility, False


def _upsert_source_link(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    entity_id: str,
    parser_version: str,
    created: bool,
    record_is_new: bool,
    bulk_links: bool,
    matched_by_doh_facility_code: bool,
    matched_link_ref: FacilityRef | None,
) -> None:
    link = None
    if not bulk_links and not created and not record_is_new:
        link = session.scalars(
            select(FacilitySourceLink).where(
                FacilitySourceLink.facility_id == facility.id,
                FacilitySourceLink.source_record_id == record.id,
            )
        ).first()
    evidence = {
        "source_entity_id": entity_id,
        "source_record_key": candidate.source_record_key,
        "parser_version": parser_version,
    }
    if matched_by_doh_facility_code:
        evidence["matched_doh_facility_id"] = candidate.health.doh_facility_id
    if matched_link_ref is not None:
        evidence["matched_crosswalk"] = {
            "agency_code": matched_link_ref.agency_code,
            "source_entity_id": matched_link_ref.source_entity_id,
            "display_name": matched_link_ref.display_name,
        }
    match_method = "new_canonical_record"
    if not created:
        if matched_by_doh_facility_code:
            match_method = "exact_doh_facility_code"
        elif matched_link_ref is not None:
            match_method = "explicit_crosswalk"
        else:
            match_method = "exact_agency_id"
    if bulk_links:
        # No per-row existence SELECT: the set-based upsert at the flush
        # boundary preserves the original match_method/confidence on conflict.
        session.info.setdefault(PENDING_LINKS_KEY, []).append(
            {
                "facility_id": facility.id,
                "source_record_id": record.id,
                "source_entity_id": entity_id,
                "match_method": match_method,
                "match_status": "automatic_high_confidence",
                "evidence": evidence,
            }
        )
    elif link is None:
        session.add(
            FacilitySourceLink(
                facility_id=facility.id,
                source_record_id=record.id,
                source_entity_id=entity_id,
                match_method=match_method,
                match_confidence=Decimal("1.000"),
                match_status="automatic_high_confidence",
                evidence=evidence,
            )
        )
    else:
        link.source_entity_id = entity_id
        # Preserve how the link was originally established. Replaying the same
        # release finds the link through the stored agency ID and must not
        # rewrite a cross-agency DOH-code match as an exact agency-ID match.
        link.match_status = "automatic_high_confidence"
        link.evidence = evidence


def _apply_location(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    parser_version: str,
    stats: IngestStats,
    assertion_keys: set[tuple[str, str]],
    created: bool,
    protect_public: bool,
    bulk_links: bool,
    current_location_by_facility: dict[uuid.UUID, FacilityLocation | None] | None,
) -> None:
    location = candidate.location
    has_coordinates = location.latitude is not None and location.longitude is not None
    # data.md §9.1: a postal address or PSGC code is usable location evidence
    # even without a point. Persist it as the current address-only location,
    # never invent coordinates, and never let it displace a coordinate-bearing
    # current location. ``with_coordinates`` stays a point count; the separate
    # ``address_only_locations`` counter measures the recovered evidence.
    has_location_claim = (
        location.latitude is not None
        or location.longitude is not None
        or bool(location.address_text)
        or bool(location.postal_code)
        or bool(location.psgc_code)
    )
    if has_location_claim:
        from geoalchemy2.elements import WKTElement

        geom = None
        if has_coordinates:
            geom = WKTElement(f"POINT({location.longitude} {location.latitude})", srid=4326)
        existing_location = None
        current_location = _resolve_current_location(
            session,
            facility=facility,
            created=created,
            current_location_by_facility=current_location_by_facility,
        )
        may_replace_current, carried_address_text = _location_precedence(
            candidate=candidate,
            has_coordinates=has_coordinates,
            current_location=current_location,
        )
        if current_location is not None and current_location.source_record_id == record.id:
            existing_location = current_location
        elif (
            current_location is not None
            and not protect_public
            and may_replace_current
            and (has_coordinates or current_location.latitude is None)
        ):
            # Only one current location is allowed per facility. The earlier
            # row keeps its own record link as history; the new claim becomes
            # current instead of rewriting provenance. An address-only claim
            # does not displace an existing coordinate-bearing location.
            current_location.is_current = False
            current_location.valid_to = date.today()
            if bulk_links:
                _sync_queued_location(session, current_location)
        if existing_location is None:
            is_current = not protect_public and (
                current_location is None
                or (may_replace_current and (has_coordinates or current_location.latitude is None))
            )
            _insert_location_row(
                session,
                facility=facility,
                candidate=candidate,
                record=record,
                geom=geom,
                carried_address_text=carried_address_text,
                is_current=is_current,
                has_coordinates=has_coordinates,
                bulk_links=bulk_links,
                protect_public=protect_public,
                current_location_by_facility=current_location_by_facility,
            )
        else:
            existing_location.geom = geom
            existing_location.latitude = location.latitude
            existing_location.longitude = location.longitude
            existing_location.precision = location.precision
            existing_location.method = location.method
            # Replaying a coordinate-only enrichment row must not erase an
            # address carried onto the row by an earlier apply.
            if not (candidate.enrichment_only and not location.address_text):
                existing_location.address_text = location.address_text
            existing_location.postal_code = location.postal_code
            existing_location.psgc_code = location.psgc_code
            existing_location.review_status = location.review_status
            if bulk_links:
                _sync_queued_location(session, existing_location)
            if current_location_by_facility is not None:
                current_location_by_facility[facility.id] = existing_location
        _record_location_claim(
            session,
            facility=facility,
            candidate=candidate,
            record=record,
            parser_version=parser_version,
            stats=stats,
            assertion_keys=assertion_keys,
            has_location_claim=has_location_claim,
        )


def _apply_parent_relationship(
    session: Session,
    *,
    facility: Facility,
    parent_facility: Facility | None,
    candidate: FacilityCandidate,
    record: SourceRecord,
    release: Release,
    agency: Agency,
    entity_id: str,
    stats: IngestStats,
) -> None:
    if parent_facility is not None:
        assert candidate.parent is not None
        if parent_facility.id == facility.id:
            session.add(
                QualityIssue(
                    source_record_id=record.id,
                    release_id=release.id,
                    issue_code="self_parent_facility",
                    severity="error",
                    message=(
                        "The candidate resolves to the same facility as its declared "
                        "parent; no relationship was written."
                    ),
                    details={
                        "facility_id": str(facility.id),
                        "parent_source_entity_id": candidate.parent.source_entity_id,
                    },
                    status="open",
                )
            )
        else:
            _upsert_parent_relationship(
                session,
                parent=parent_facility,
                child=facility,
                parent_ref=candidate.parent,
                child_ref=FacilityRef(
                    agency_code=agency.short_code,
                    source_entity_id=entity_id,
                    display_name=candidate.display_name,
                ),
                record=record,
                stats=stats,
            )
