"""Identity lookup, assertion, and sector helpers for canonical writes.

Extracted from ``canonical``: exact facility lookups by agency entity and by
cross-agency reference, public slug allocation, source-claim assertions,
publication protection, PhilHealth sector/ownership resolution, and the unset
placeholder check. ``canonical`` re-exports every name here so existing imports
from that module keep working unchanged. This module depends on
``canonical_flush`` only for the bulk assertion staging keys.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from philfacilities_core.db.models import (
    Agency,
    AttributeAssertion,
    Dataset,
    Facility,
    FacilityChangeEvent,
    FacilityRelationship,
    FacilitySourceLink,
    PublicationGate,
    Release,
    SourceRecord,
)
from philfacilities_core.domain.taxonomy import (
    DISCOVERY_CANDIDATE,
    GOVERNMENT_FACILITY,
    GOVERNMENT_UNSPECIFIED,
    PRIVATE_PUBLIC_SERVICE_PROVIDER,
    PRIVATE_UNSPECIFIED,
    UNKNOWN,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.contracts import (
    FacilityCandidate,
    FacilityRef,
    ParentRef,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    BULK_ASSERTIONS_KEY,
    PENDING_ASSERTIONS_KEY,
)
from philfacilities_ingest.pipeline.common import (
    _slug,
)
from philfacilities_ingest.pipeline.release import (
    _dataset_is_public,
)
from philfacilities_ingest.pipeline.stats import (
    IngestStats,
)


def _find_facility_for_entity(
    session: Session,
    agency_id: uuid.UUID,
    entity_id: str,
    facility_by_entity: dict[str, uuid.UUID | Facility] | None = None,
) -> Facility | None:
    if facility_by_entity is not None:
        cached = facility_by_entity.get(entity_id)
        if cached is None:
            return None
        if isinstance(cached, Facility):
            # A facility created earlier in this unflushed batch has no
            # persistent identity yet, so the identity map cannot resolve it.
            # Return the pending instance directly instead of creating a
            # second facility for the same entity.
            return cached
        return session.get(Facility, cached)
    facility_id = session.scalar(
        select(FacilitySourceLink.facility_id)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .where(
            Dataset.agency_id == agency_id,
            FacilitySourceLink.source_entity_id == entity_id,
        )
        .order_by(Release.retrieved_at.desc())
        .limit(1)
    )
    if facility_id is None:
        return None
    return session.get(Facility, facility_id)


def _find_facility_by_ref(
    session: Session,
    ref: FacilityRef,
    *,
    current_agency: Agency,
    facility_by_entity: dict[str, uuid.UUID | Facility] | None = None,
) -> Facility | None:
    """Resolve an explicit cross-agency reference through a stored source link.

    Names are never used here. A curated crosswalk is only a pointer to an
    exact agency entity ID, and the first matching link (newest release first)
    is the one the source evidence identifies.
    """

    if ref.agency_code == current_agency.short_code and facility_by_entity is not None:
        cached = facility_by_entity.get(ref.source_entity_id)
        if isinstance(cached, Facility):
            return cached
        if cached is not None:
            facility = session.get(Facility, cached)
            if facility is not None:
                return facility
    facility_id = session.scalar(
        select(FacilitySourceLink.facility_id)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .where(
            Agency.short_code == ref.agency_code,
            FacilitySourceLink.source_entity_id == ref.source_entity_id,
        )
        .order_by(Release.retrieved_at.desc())
        .limit(1)
    )
    if facility_id is None:
        return None
    return session.get(Facility, facility_id)


def _upsert_parent_relationship(
    session: Session,
    *,
    parent: Facility,
    child: Facility,
    parent_ref: ParentRef,
    child_ref: FacilityRef,
    record: SourceRecord,
    stats: IngestStats,
) -> None:
    """Write the idempotent ``PARENT_OF`` edge (parent subject, child object)."""

    existing = session.scalars(
        select(FacilityRelationship).where(
            FacilityRelationship.subject_facility_id == parent.id,
            FacilityRelationship.object_facility_id == child.id,
            FacilityRelationship.relationship_type == "PARENT_OF",
        )
    ).first()
    evidence = {
        "relationship_type": "PARENT_OF",
        "parent_agency_code": parent_ref.agency_code,
        "parent_source_entity_id": parent_ref.source_entity_id,
        "parent_display_name": parent_ref.display_name,
        "child_agency_code": child_ref.agency_code,
        "child_source_entity_id": child_ref.source_entity_id,
        "child_display_name": child_ref.display_name,
        **(parent_ref.evidence or {}),
    }
    if existing is None:
        session.add(
            FacilityRelationship(
                subject_facility_id=parent.id,
                object_facility_id=child.id,
                relationship_type="PARENT_OF",
                source_record_id=record.id,
                evidence=evidence,
            )
        )
        stats["relationships"] += 1
        return
    existing.source_record_id = record.id
    existing.evidence = evidence


def _new_slug(session: Session, name: str, used_slugs: set[str] | None = None) -> str:
    """Return an unused public slug.

    Slugs identify the facility, not the source that first reported it. A
    source agency suffix is deliberately absent: after consolidation a single
    facility may carry evidence from several datasets. Identically named
    facilities still receive a numeric suffix.

    Bulk sources can contain hundreds of identically named facilities (for
    example ``Barangay Health Station``). Querying the database once per suffix
    turns that into quadratic work, so callers that ingest many rows pass a
    preloaded set which is updated in memory.
    """

    base = _slug(name) or "facility"
    candidate = base
    suffix = 1
    if used_slugs is not None:
        while candidate in used_slugs:
            suffix += 1
            candidate = f"{base}-{suffix}"
        used_slugs.add(candidate)
        return candidate
    while session.scalars(select(Facility.id).where(Facility.slug == candidate)).first():
        suffix += 1
        candidate = f"{base}-{suffix}"
    return candidate


def _add_assertion(
    session: Session,
    *,
    facility_id: uuid.UUID,
    source_record_id: uuid.UUID,
    attribute: str,
    raw_value: Any,
    normalized_value: Any,
    version: str,
    source_field: str | None = None,
    existing: set[tuple[str, str]] | None = None,
) -> None:
    normalized = None if normalized_value is None else str(normalized_value)
    if existing is not None:
        key = (attribute, normalized or "")
        if key in existing:
            return
        existing.add(key)
    row = {
        "facility_id": facility_id,
        "attribute_name": attribute,
        "source_record_id": source_record_id,
        "source_field": source_field or attribute,
        "raw_value": None if raw_value is None else str(raw_value),
        "normalized_value": normalized,
        "transformation_version": version,
        "review_status": "source_supplied",
    }
    if session.info.get(BULK_ASSERTIONS_KEY):
        # Large releases produce well over a million assertion rows. Keeping
        # one ORM instance per row retains them in the session identity map
        # until commit, which is enough to exhaust memory on the 60k-school
        # Project Bukas release. Batch them as plain mappings instead and let
        # the runner insert them after the facility rows are flushed.
        session.info.setdefault(PENDING_ASSERTIONS_KEY, []).append(row)
        return
    session.add(AttributeAssertion(**row))


def _assert_facility_fields(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    inclusion_class: str,
    version: str,
    existing: set[tuple[str, str]] | None = None,
) -> None:
    """Record the source's claim for every canonical field it supplies.

    The pipeline currently preserves typed source rows and links them to a
    facility, but only a handful of fields had explicit assertions.  These
    claims are what the facility profile exposes as field-level provenance, so
    they must be written for the values actually applied rather than inferred
    later from the canonical row.
    """

    claims = (
        ("display_name", candidate.display_name),
        ("facility_type", candidate.facility_type),
        ("facility_subtype", candidate.facility_subtype),
        ("facility_kind", candidate.facility_kind),
        ("ownership", candidate.ownership),
        ("ownership_type", candidate.ownership_type),
        ("operator_type", candidate.operator_type),
        ("access_conditions", candidate.access_conditions),
        ("record_status", candidate.record_status),
        ("inclusion_class", inclusion_class),
    )
    for attribute, value in claims:
        if value in (None, "", "unknown", "UNKNOWN"):
            continue
        _add_assertion(
            session,
            facility_id=facility.id,
            source_record_id=record.id,
            attribute=attribute,
            raw_value=value,
            normalized_value=value,
            version=version,
            existing=existing,
        )


def _protects_public_facility(
    *,
    dataset: Dataset,
    gate: PublicationGate,
    facility: Facility,
    created: bool,
) -> bool:
    """True when an internal release must not rewrite a public facility.

    Internal releases still record assertions and child rows as evidence; those
    rows are filtered by source-record rights when read. Canonical identity,
    location, profile values, and publication state stay with the rights-cleared
    source that made the facility public.
    """

    return (
        not created
        and facility.publication_status == "public"
        and not _dataset_is_public(dataset, gate)
    )


def _apply_sector_ownership(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    dataset: Dataset,
    gate: PublicationGate,
    parser_version: str,
    stats: IngestStats,
    sector_by_facility: dict[uuid.UUID, set[str]] | None,
) -> None:
    """Resolve ownership from the source's explicit government/private sector code.

    PhilHealth's provider directory publishes a ``SEC`` value per accreditation. It
    is source-supplied sector evidence, not an inference from accreditation itself.
    A facility is only classified when every known accreditation agrees; a mixed
    facility stays ``unknown`` and is labelled ``DISCOVERY_CANDIDATE``. An explicit
    ownership value from a stronger source is never overwritten, and publication
    still follows the source rights gate rather than the class label.
    """

    if (candidate.ownership or "").strip().lower() != "unknown":
        return
    if not candidate.accreditations or sector_by_facility is None:
        return
    if _protects_public_facility(dataset=dataset, gate=gate, facility=facility, created=False):
        # Sector evidence from an internal-only accreditation directory must not
        # reclassify a public facility. The accreditation rows and assertions are
        # still stored and filtered on read.
        return
    sectors = sector_by_facility.setdefault(facility.id, set())
    for accreditation in candidate.accreditations:
        value = (accreditation.sector_code or "").strip().upper()
        if value in {"G", "P"}:
            sectors.add(value)
    if sectors == {"G"}:
        ownership, ownership_type, inclusion_class = (
            "government",
            GOVERNMENT_UNSPECIFIED,
            GOVERNMENT_FACILITY,
        )
    elif sectors == {"P"}:
        ownership, ownership_type, inclusion_class = (
            "private",
            PRIVATE_UNSPECIFIED,
            PRIVATE_PUBLIC_SERVICE_PROVIDER,
        )
    else:
        ownership, ownership_type, inclusion_class = UNKNOWN.lower(), UNKNOWN, DISCOVERY_CANDIDATE
    if (
        facility.ownership == ownership
        and facility.ownership_type == ownership_type
        and facility.inclusion_class == inclusion_class
    ):
        return
    old = {
        "ownership": facility.ownership,
        "ownership_type": facility.ownership_type,
        "inclusion_class": facility.inclusion_class,
    }
    facility.ownership = ownership
    facility.ownership_type = ownership_type
    facility.inclusion_class = inclusion_class
    publication = "public" if _dataset_is_public(dataset, gate) else "internal"
    facility.publication_status = publication
    facility.updated_at = datetime.now(UTC)
    stats["facilities_updated"] += 1
    for attribute in ("ownership", "ownership_type", "inclusion_class"):
        session.add(
            FacilityChangeEvent(
                facility_id=facility.id,
                change_type="attribute_updated",
                attribute_name=attribute,
                old_value={"value": old[attribute]},
                new_value={"value": getattr(facility, attribute)},
                source_record_id=record.id,
                changed_by=f"ingest:{parser_version}",
            )
        )


_PLACEHOLDER_VALUES = {"", "unknown", "unset", "discovery_candidate"}


def _is_unset(value: object) -> bool:
    """True when a canonical field carries no established value yet."""

    return value is None or (
        isinstance(value, str) and value.strip().casefold() in _PLACEHOLDER_VALUES
    )
