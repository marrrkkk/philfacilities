"""Location/create sub-helpers for canonical writes.

Extracted from ``canonical_apply``: facility creation/queueing and in-place
update, plus current-location resolution, precedence, row insertion, and
location-claim recording. ``canonical_apply`` re-exports every name here so
existing imports from that module keep working unchanged. This module must
not import ``canonical_apply`` or ``canonical``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from philfacilities_core.db.models import (
    Dataset,
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    QualityIssue,
    Release,
    SourceRecord,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

import philfacilities_ingest.native as native
from philfacilities_ingest.contracts import (
    FacilityCandidate,
)
from philfacilities_ingest.domain.identity import (
    normalize_display_name,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_FACILITIES_KEY,
    PENDING_LOCATIONS_KEY,
    QUEUED_FACILITIES_KEY,
    QUEUED_LOCATIONS_KEY,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _add_assertion,
    _is_unset,
    _new_slug,
)
from philfacilities_ingest.pipeline.release_rollback import (
    FacilityUpdatePrefetch,
    capture_facility_snapshot,
)
from philfacilities_ingest.pipeline.stats import (
    IngestStats,
)


def _queue_created_facility(
    session: Session,
    *,
    facility: Facility,
) -> None:
    queued_facility = {
        "id": facility.id,
        "slug": facility.slug,
        "display_name": facility.display_name,
        "official_name": facility.official_name,
        "facility_type": facility.facility_type,
        "facility_subtype": facility.facility_subtype,
        "facility_kind": facility.facility_kind,
        "inclusion_class": facility.inclusion_class,
        "ownership": facility.ownership,
        "ownership_type": facility.ownership_type,
        "operator_type": facility.operator_type,
        "access_conditions": facility.access_conditions,
        "record_status": facility.record_status,
        "publication_status": facility.publication_status,
        "is_synthetic": facility.is_synthetic,
        "updated_at": facility.updated_at,
    }
    session.info.setdefault(PENDING_FACILITIES_KEY, []).append(queued_facility)
    session.info.setdefault(QUEUED_FACILITIES_KEY, {})[facility.id] = queued_facility


def _create_new_facility(
    session: Session,
    *,
    candidate: FacilityCandidate,
    record: SourceRecord,
    release: Release,
    dataset: Dataset,
    entity_id: str,
    inclusion_class: str,
    can_be_public: bool,
    bulk_facilities: bool,
    used_slugs: set[str] | None,
    new_facilities: list[Facility] | None,
    facility_by_entity: dict[str, uuid.UUID | Facility] | None,
    parser_version: str,
    stats: IngestStats,
    update_prefetch: FacilityUpdatePrefetch | None,
) -> Facility | None:
    if not candidate.display_name:
        session.add(
            QualityIssue(
                facility_id=None,
                source_record_id=record.id,
                release_id=release.id,
                issue_code="unresolved_source_record",
                severity="error",
                message=(
                    "Source row could not be linked to an existing facility by its stable "
                    "agency identifier; no record was created."
                ),
                details={
                    "source_entity_id": entity_id,
                    "source_record_key": candidate.source_record_key,
                },
                status="open",
            )
        )
        stats["unresolved"] += 1
        return None, False
    display_name = normalize_display_name(candidate.display_name)
    facility = Facility(
        # Assign the primary key client-side so a bulk load does not need a
        # flush (and a database round trip) per created facility. SQLAlchemy
        # can then batch the INSERTs during the periodic flush.
        id=native.uuid7() if bulk_facilities else uuid.uuid4(),
        slug=_new_slug(session, display_name, used_slugs=used_slugs),
        display_name=display_name,
        official_name=candidate.display_name,
        facility_type=candidate.facility_type,
        facility_subtype=candidate.facility_subtype,
        facility_kind=candidate.facility_kind or "facility",
        inclusion_class=inclusion_class,
        ownership=candidate.ownership,
        ownership_type=candidate.ownership_type,
        operator_type=candidate.operator_type,
        access_conditions=candidate.access_conditions,
        record_status=candidate.record_status,
        publication_status="public" if can_be_public else "internal",
        is_synthetic=dataset.is_synthetic,
        updated_at=datetime.now(UTC),
    )
    if bulk_facilities:
        # Keep the transient object for in-batch lookups, but stage the row
        # for one binary COPY + INSERT at the next flush boundary.
        _queue_created_facility(session, facility=facility)
    else:
        session.add(facility)
    if new_facilities is not None:
        new_facilities.append(facility)
    capture_facility_snapshot(
        session,
        release=release,
        facility=facility,
        was_created=True,
        prefetch=update_prefetch,
    )
    if facility_by_entity is not None:
        facility_by_entity[entity_id] = facility
    stats["facilities_created"] += 1
    session.add(
        FacilityChangeEvent(
            facility_id=facility.id,
            change_type="facility_created",
            attribute_name=None,
            old_value=None,
            new_value={
                "display_name": facility.display_name,
                "facility_type": facility.facility_type,
                "ownership": facility.ownership,
            },
            source_record_id=record.id,
            changed_by=f"ingest:{parser_version}",
        )
    )
    return facility


def _update_facility_in_place(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    release: Release,
    inclusion_class: str,
    can_be_public: bool,
    protect_public: bool,
    parser_version: str,
    stats: IngestStats,
    update_prefetch: FacilityUpdatePrefetch | None,
) -> None:
    capture_facility_snapshot(
        session,
        release=release,
        facility=facility,
        was_created=False,
        prefetch=update_prefetch,
    )
    changed = {}
    if not protect_public:
        # Enrichment-only releases carry no ownership evidence. They must
        # never replace an identified school or hospital's class with a
        # discovery placeholder merely because their own row says "unknown".
        has_classification_evidence = candidate.inclusion_class is not None or (
            candidate.ownership or ""
        ).strip().lower() not in ("", "unknown")
        updates = {
            "display_name": normalize_display_name(candidate.display_name),
            "facility_subtype": candidate.facility_subtype,
            "inclusion_class": (inclusion_class if has_classification_evidence else None),
            "ownership": candidate.ownership,
            "ownership_type": candidate.ownership_type,
            "operator_type": candidate.operator_type,
            "record_status": candidate.record_status,
        }
        for attribute, new_value in updates.items():
            old_value = getattr(facility, attribute)
            # Enrichment-only releases (for example resource observations)
            # carry no facility name or sector. Never let a blank/unknown
            # placeholder erase a value already established by an
            # identifying source release.
            if new_value in (None, "", "unknown", "UNKNOWN"):
                continue
            # A later enrichment release may fill a gap, but it must not
            # rename the facility or replace an established classification.
            # DISCOVERY_CANDIDATE and unknown are placeholders, not
            # established values.
            if candidate.enrichment_only and (
                attribute == "display_name" or not _is_unset(old_value)
            ):
                continue
            if new_value != old_value:
                setattr(facility, attribute, new_value)
                changed[attribute] = {"old": old_value, "new": new_value}
        if (
            candidate.access_conditions
            and not candidate.enrichment_only
            and candidate.access_conditions != facility.access_conditions
        ):
            old_conditions = facility.access_conditions
            facility.access_conditions = candidate.access_conditions
            changed["access_conditions"] = {
                "old": old_conditions,
                "new": candidate.access_conditions,
            }
        if can_be_public and facility.publication_status != "public":
            old_publication = facility.publication_status
            facility.publication_status = "public"
            changed["publication_status"] = {
                "old": old_publication,
                "new": "public",
            }
    if changed:
        facility.updated_at = datetime.now(UTC)
        stats["facilities_updated"] += 1
        for attribute, values in changed.items():
            session.add(
                FacilityChangeEvent(
                    facility_id=facility.id,
                    change_type="attribute_updated",
                    attribute_name=attribute,
                    old_value={"value": values["old"]},
                    new_value={"value": values["new"]},
                    source_record_id=record.id,
                    changed_by=f"ingest:{parser_version}",
                )
            )


def _resolve_current_location(
    session: Session,
    *,
    facility: Facility,
    created: bool,
    current_location_by_facility: dict[uuid.UUID, FacilityLocation | None] | None,
) -> FacilityLocation | None:
    # Track the latest location object per facility for this run. Without
    # this, a second source row for the same entity in the same unflushed
    # batch cannot see the first row's pending "current" location and would
    # insert a second one.
    if current_location_by_facility is not None:
        if facility.id in current_location_by_facility:
            current_location = current_location_by_facility[facility.id]
        else:
            current_location = (
                None
                if created
                else session.scalars(
                    select(FacilityLocation).where(
                        FacilityLocation.facility_id == facility.id,
                        FacilityLocation.is_current.is_(True),
                    )
                ).first()
            )
            current_location_by_facility[facility.id] = current_location
    else:
        # A facility created in this call cannot already have a current
        # location, so skip the lookup entirely for new bulk-load rows.
        current_location = (
            None
            if created
            else session.scalars(
                select(FacilityLocation).where(
                    FacilityLocation.facility_id == facility.id,
                    FacilityLocation.is_current.is_(True),
                )
            ).first()
        )
    return current_location


def _location_precedence(
    *,
    candidate: FacilityCandidate,
    has_coordinates: bool,
    current_location: FacilityLocation | None,
) -> tuple[bool, str | None]:
    location = candidate.location
    # An enrichment-only row may fill a missing location but must not
    # replace an established address with a less complete duplicate. It may
    # still promote coordinates over an address-only claim.
    fills_missing_location = current_location is not None and current_location.latitude is None
    may_replace_current = (
        not candidate.enrichment_only
        or current_location is None
        or (has_coordinates and fills_missing_location)
    )
    # A coordinate-only enrichment claim replaces an address-only current
    # location. Keep the established address on the new current row instead
    # of blanking it; the older location row remains as history and the
    # address assertion stays attached to its own source record.
    carried_address_text = None
    if (
        candidate.enrichment_only
        and may_replace_current
        and has_coordinates
        and current_location is not None
        and current_location.latitude is None
        and not location.address_text
    ):
        carried_address_text = current_location.address_text
    return may_replace_current, carried_address_text


def _insert_location_row(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    geom,
    carried_address_text: str | None,
    is_current: bool,
    has_coordinates: bool,
    bulk_links: bool,
    protect_public: bool,
    current_location_by_facility: dict[uuid.UUID, FacilityLocation | None] | None,
) -> None:
    location = candidate.location
    new_location_id = native.uuid7()
    new_location = FacilityLocation(
        id=new_location_id,
        geom=geom,
        facility_id=facility.id,
        source_record_id=record.id,
        latitude=location.latitude,
        longitude=location.longitude,
        precision=location.precision,
        method=location.method,
        address_text=location.address_text or carried_address_text,
        postal_code=location.postal_code,
        psgc_code=location.psgc_code,
        review_status=location.review_status,
        # An internal-only release cannot replace the coordinate shown
        # for an already public facility. Its claim is stored as
        # non-current history and hidden by the read-side gate.
        is_current=is_current,
    )
    if bulk_links:
        # Bulk path: keep the transient object for in-batch precedence,
        # but write the row through binary COPY at the flush boundary.
        queued = {
            "id": new_location_id,
            "facility_id": facility.id,
            "source_record_id": record.id,
            "geom": (
                native.ewkb_point(float(location.longitude), float(location.latitude))
                if has_coordinates
                else None
            ),
            "latitude": location.latitude,
            "longitude": location.longitude,
            "precision": location.precision,
            "method": location.method,
            "address_text": location.address_text or carried_address_text,
            "postal_code": location.postal_code,
            "psgc_code": location.psgc_code,
            "review_status": location.review_status,
            "is_current": is_current,
            "valid_to": None,
        }
        session.info.setdefault(PENDING_LOCATIONS_KEY, []).append(queued)
        session.info.setdefault(QUEUED_LOCATIONS_KEY, {})[new_location_id] = queued
    else:
        new_location.geom = geom
        session.add(new_location)
    if current_location_by_facility is not None and not protect_public and new_location.is_current:
        current_location_by_facility[facility.id] = new_location


def _record_location_claim(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    parser_version: str,
    stats: IngestStats,
    assertion_keys: set[tuple[str, str]],
    has_location_claim: bool,
) -> None:
    location = candidate.location
    if location.latitude is not None and location.longitude is not None:
        stats["with_coordinates"] += 1
    elif has_location_claim:
        stats["address_only_locations"] += 1
    stats["precision"][location.precision] = stats["precision"].get(location.precision, 0) + 1
    if location.psgc_code:
        _add_assertion(
            session,
            facility_id=facility.id,
            source_record_id=record.id,
            attribute="psgc_code",
            raw_value=location.psgc_code,
            normalized_value=location.psgc_code,
            version=parser_version,
            existing=assertion_keys,
        )
    for attribute, value in (
        ("location.latitude", location.latitude),
        ("location.longitude", location.longitude),
        ("location.precision", location.precision),
        ("location.method", location.method),
        ("location.address_text", location.address_text),
        ("location.postal_code", location.postal_code),
    ):
        if value in (None, ""):
            continue
        _add_assertion(
            session,
            facility_id=facility.id,
            source_record_id=record.id,
            attribute=attribute,
            raw_value=value,
            normalized_value=value,
            version=parser_version,
            existing=assertion_keys,
        )
