"""Canonical facility writes: identity, attributes, locations, and child rows.

The apply-candidate core (``_apply_candidate``) and cross-source flagging stay
here; the candidate-apply sub-steps it orchestrates live in
``canonical_apply``. Bulk staging/flush writers live in ``canonical_flush``
and identity, assertion, and sector helpers live in ``canonical_identity``;
both are re-exported below (redundant-alias style) so every import that
worked from this module keeps working unchanged, with object identity
preserved.
"""

from __future__ import annotations

import uuid
import warnings as warnings
from datetime import UTC as UTC
from datetime import date as date
from datetime import datetime as datetime
from decimal import Decimal as Decimal
from typing import Any as Any

from philfacilities_core.db.models import (
    Agency,
    AttributeAssertion,
    Dataset,
    Facility,
    FacilityLocation,
    PublicationGate,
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
    FacilityRelationship as FacilityRelationship,
)
from philfacilities_core.db.models import (
    FacilitySourceLink as FacilitySourceLink,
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
from philfacilities_core.domain.taxonomy import (
    DISCOVERY_CANDIDATE,
    PUBLIC_INCLUSION_CLASSES,
    derive_inclusion_class,
)
from philfacilities_core.domain.taxonomy import (
    GOVERNMENT_FACILITY as GOVERNMENT_FACILITY,
)
from philfacilities_core.domain.taxonomy import (
    GOVERNMENT_UNSPECIFIED as GOVERNMENT_UNSPECIFIED,
)
from philfacilities_core.domain.taxonomy import (
    PRIVATE_PUBLIC_SERVICE_PROVIDER as PRIVATE_PUBLIC_SERVICE_PROVIDER,
)
from philfacilities_core.domain.taxonomy import (
    PRIVATE_UNSPECIFIED as PRIVATE_UNSPECIFIED,
)
from philfacilities_core.domain.taxonomy import (
    UNKNOWN as UNKNOWN,
)
from sqlalchemy import select
from sqlalchemy import text as text
from sqlalchemy.exc import SADeprecationWarning as SADeprecationWarning
from sqlalchemy.orm import Session

from philfacilities_ingest import native as native
from philfacilities_ingest.contracts import (
    FacilityCandidate,
)
from philfacilities_ingest.contracts import (
    FacilityRef as FacilityRef,
)
from philfacilities_ingest.contracts import (
    ParentRef as ParentRef,
)
from philfacilities_ingest.domain.eligibility import (
    exclusion_reason,
)
from philfacilities_ingest.domain.identity import (
    normalize_display_name as normalize_display_name,
)
from philfacilities_ingest.domain.matching import (
    enqueue_cross_source_candidates,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    BULK_ASSERTIONS_KEY as BULK_ASSERTIONS_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    BULK_FACILITIES_KEY as BULK_FACILITIES_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    DOMAIN_SPECS as DOMAIN_SPECS,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    FACILITY_TEMP_TABLE as FACILITY_TEMP_TABLE,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    LINK_TEMP_TABLE as LINK_TEMP_TABLE,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    LOCATION_TEMP_TABLE as LOCATION_TEMP_TABLE,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_ASSERTIONS_KEY as PENDING_ASSERTIONS_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_DOMAIN_KEY as PENDING_DOMAIN_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_FACILITIES_KEY as PENDING_FACILITIES_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_LINKS_KEY as PENDING_LINKS_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    PENDING_LOCATIONS_KEY as PENDING_LOCATIONS_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    QUEUED_DOMAIN_KEY as QUEUED_DOMAIN_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    QUEUED_FACILITIES_KEY as QUEUED_FACILITIES_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    QUEUED_LOCATIONS_KEY as QUEUED_LOCATIONS_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _copy_mappings as _copy_mappings,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _flush_new_facilities as _flush_new_facilities,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _queue_domain_profile as _queue_domain_profile,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _sync_queued_domain as _sync_queued_domain,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _sync_queued_facility as _sync_queued_facility,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _sync_queued_location as _sync_queued_location,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    flush_attribute_assertions as flush_attribute_assertions,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    flush_facility_locations as flush_facility_locations,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    flush_facility_source_links as flush_facility_source_links,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    flush_new_facilities_set as flush_new_facilities_set,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    flush_typed_domain_profiles as flush_typed_domain_profiles,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _PLACEHOLDER_VALUES as _PLACEHOLDER_VALUES,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _add_assertion as _add_assertion,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _apply_sector_ownership as _apply_sector_ownership,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _assert_facility_fields as _assert_facility_fields,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _find_facility_by_ref as _find_facility_by_ref,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _find_facility_for_entity as _find_facility_for_entity,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _is_unset as _is_unset,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _new_slug as _new_slug,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _protects_public_facility as _protects_public_facility,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _upsert_parent_relationship as _upsert_parent_relationship,
)
from philfacilities_ingest.pipeline.common import (
    _slug as _slug,
)
from philfacilities_ingest.pipeline.release import (
    _dataset_is_public,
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


def _apply_candidate(
    session: Session,
    *,
    candidate: FacilityCandidate,
    release: Release,
    record: SourceRecord,
    agency: Agency,
    dataset: Dataset,
    gate: PublicationGate,
    parser_version: str,
    stats: IngestStats,
    enqueue_matches: bool = True,
    used_slugs: set[str] | None = None,
    facility_by_entity: dict[str, uuid.UUID | Facility] | None = None,
    facility_by_doh_id: dict[str, uuid.UUID | None] | None = None,
    sector_by_facility: dict[uuid.UUID, set[str]] | None = None,
    pending_matches: list[tuple[Facility, SourceRecord]] | None = None,
    new_facilities: list[Facility] | None = None,
    current_location_by_facility: dict[uuid.UUID, FacilityLocation | None] | None = None,
    record_is_new: bool = False,
    update_prefetch: FacilityUpdatePrefetch | None = None,
) -> Facility | None:

    from philfacilities_ingest.pipeline.canonical_apply import (
        _apply_facility_functions,
        _apply_health_profile,
        _apply_health_regulatory_rows,
        _apply_location,
        _apply_parent_relationship,
        _apply_school_profile,
        _apply_utility_profile,
        _create_or_update_facility,
        _resolve_candidate_facility,
        _resolve_parent_facility,
        _upsert_source_link,
    )

    entity_id = candidate.source_entity_id or candidate.source_record_key
    bulk_facilities = session.info.get(BULK_FACILITIES_KEY, False)

    (
        facility,
        matched_link_ref,
        ambiguous_doh_code,
        matched_by_doh_facility_code,
    ) = _resolve_candidate_facility(
        session,
        candidate=candidate,
        agency=agency,
        entity_id=entity_id,
        facility_by_entity=facility_by_entity,
        facility_by_doh_id=facility_by_doh_id,
    )

    if ambiguous_doh_code:
        session.add(
            QualityIssue(
                source_record_id=record.id,
                release_id=release.id,
                issue_code="ambiguous_doh_facility_code",
                severity="error",
                message=(
                    "DOH facility code resolves to more than one canonical facility; "
                    "no record was created or changed."
                ),
                details={"doh_facility_id": candidate.health.doh_facility_id},
                status="open",
            )
        )
        stats["unresolved"] += 1
        return None
    inclusion_class = candidate.inclusion_class or derive_inclusion_class(candidate.ownership)
    if inclusion_class not in (*PUBLIC_INCLUSION_CLASSES, DISCOVERY_CANDIDATE):
        raise ValueError(f"Unsupported inclusion class {inclusion_class!r}")
    excluded = exclusion_reason(candidate)
    if excluded:
        stats["excluded_rows"] += 1
        session.add(
            QualityIssue(
                source_record_id=record.id,
                release_id=release.id,
                issue_code="policy_excluded",
                severity="info",
                message=f"Row excluded from the facility registry: {excluded}.",
                details={
                    "facility_type": candidate.facility_type,
                    "facility_subtype": candidate.facility_subtype,
                    "facility_kind": candidate.facility_kind,
                },
                status="closed",
            )
        )
        return None
    # Publication is a rights/safety decision, not a classification decision.
    # Records whose ownership is unknown stay public and are labelled
    # DISCOVERY_CANDIDATE, so the registry can maximize coverage without
    # asserting an owner the source never supplied.
    can_be_public = _dataset_is_public(dataset, gate)
    # Canonical fields of an already public facility are owned by the
    # rights-cleared release that published it. Internal releases may still add
    # assertions and gated child rows, but not rewrite what the public sees.
    protect_public = facility is not None and _protects_public_facility(
        dataset=dataset, gate=gate, facility=facility, created=False
    )

    if facility is None and candidate.link_only:
        # A stale or community-compiled enrichment layer can carry identifiers
        # that no longer exist in the registry. Creating a facility from such a
        # row would publish an outdated school and could duplicate a renamed or
        # split record, so the row is retained as source evidence but never
        # promoted to the canonical registry.
        session.add(
            QualityIssue(
                source_record_id=record.id,
                release_id=release.id,
                issue_code="unmatched_link_only_row",
                severity="info",
                message=(
                    "Link-only enrichment row has no facility with this agency "
                    "entity ID; no record was created."
                ),
                details={
                    "source_entity_id": entity_id,
                    "source_record_key": candidate.source_record_key,
                },
                status="open",
            )
        )
        stats["unresolved"] += 1
        return None

    if facility is not None and facility_by_entity is not None:
        # A crosswalk or DOH-code match still resolves this source entity for
        # later rows in the same release, including a child that points at a
        # parent candidate by its own agency ID.
        facility_by_entity[entity_id] = facility

    parent_facility, parent_unresolved = _resolve_parent_facility(
        session,
        candidate=candidate,
        agency=agency,
        facility_by_entity=facility_by_entity,
        record=record,
        release=release,
        stats=stats,
    )
    if parent_unresolved:
        return None

    facility, created = _create_or_update_facility(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        release=release,
        dataset=dataset,
        entity_id=entity_id,
        inclusion_class=inclusion_class,
        can_be_public=can_be_public,
        protect_public=protect_public,
        bulk_facilities=bulk_facilities,
        used_slugs=used_slugs,
        new_facilities=new_facilities,
        facility_by_entity=facility_by_entity,
        parser_version=parser_version,
        stats=stats,
        update_prefetch=update_prefetch,
    )
    if facility is None:
        return None

    # A facility or source record created in this call cannot already have
    # assertions, so the per-row existence query is only needed when both the
    # facility and its source record predate this run.
    assertion_keys = (
        set()
        if created or record_is_new
        else {
            (attribute, normalized or "")
            for attribute, normalized in session.execute(
                select(
                    AttributeAssertion.attribute_name,
                    AttributeAssertion.normalized_value,
                ).where(
                    AttributeAssertion.facility_id == facility.id,
                    AttributeAssertion.source_record_id == record.id,
                )
            )
        }
    )
    _assert_facility_fields(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        inclusion_class=inclusion_class,
        version=parser_version,
        existing=assertion_keys,
    )

    bulk_links = session.info.get(BULK_ASSERTIONS_KEY, False)
    _upsert_source_link(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        entity_id=entity_id,
        parser_version=parser_version,
        created=created,
        record_is_new=record_is_new,
        bulk_links=bulk_links,
        matched_by_doh_facility_code=matched_by_doh_facility_code,
        matched_link_ref=matched_link_ref,
    )

    _apply_location(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        parser_version=parser_version,
        stats=stats,
        assertion_keys=assertion_keys,
        created=created,
        protect_public=protect_public,
        bulk_links=bulk_links,
        current_location_by_facility=current_location_by_facility,
    )

    _apply_facility_functions(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        parser_version=parser_version,
        stats=stats,
        assertion_keys=assertion_keys,
        created=created,
        record_is_new=record_is_new,
    )

    _apply_school_profile(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        parser_version=parser_version,
        assertion_keys=assertion_keys,
        created=created,
        protect_public=protect_public,
        bulk_facilities=bulk_facilities,
        update_prefetch=update_prefetch,
    )

    _apply_health_profile(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        parser_version=parser_version,
        assertion_keys=assertion_keys,
        created=created,
        protect_public=protect_public,
        bulk_facilities=bulk_facilities,
        update_prefetch=update_prefetch,
    )

    _apply_utility_profile(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        parser_version=parser_version,
        assertion_keys=assertion_keys,
        created=created,
        protect_public=protect_public,
        bulk_facilities=bulk_facilities,
    )

    _apply_health_regulatory_rows(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        bulk_facilities=bulk_facilities,
        created=created,
        record_is_new=record_is_new,
        stats=stats,
    )

    _apply_sector_ownership(
        session,
        facility=facility,
        candidate=candidate,
        record=record,
        dataset=dataset,
        gate=gate,
        parser_version=parser_version,
        stats=stats,
        sector_by_facility=sector_by_facility,
    )

    _apply_parent_relationship(
        session,
        facility=facility,
        parent_facility=parent_facility,
        candidate=candidate,
        record=record,
        release=release,
        agency=agency,
        entity_id=entity_id,
        stats=stats,
    )

    if enqueue_matches:
        if pending_matches is not None:
            # Cross-source matching is a post-ingest concern. Collect the rows
            # now and run the matcher after the candidate loop has flushed, so
            # the hot apply path never flushes per row.
            pending_matches.append((facility, record))
        else:
            _maybe_flag_cross_source(session, facility, agency, record, release, stats)
    if bulk_facilities:
        # Ownership refinement and other post-create updates mutate the
        # transient object; carry them into the COPY row before flush.
        _sync_queued_facility(session, facility)
    return facility


def _maybe_flag_cross_source(
    session: Session,
    facility: Facility,
    agency: Agency,
    record: SourceRecord,
    release: Release,
    stats: IngestStats,
) -> None:
    # Sessions use autoflush=False. The matcher queries for the source link and current
    # location that were just added for this record, so flush before it runs.
    session.flush()
    created = enqueue_cross_source_candidates(
        session,
        source_record=record,
        source_facility=facility,
        source_agency=agency,
    )
    if not created:
        return
    stats["candidate_matches"] += len(created)
    for match in created:
        details = {
            "match_candidate_id": str(match.id),
            "candidate_key": match.candidate_key,
            "candidate_facility_id": str(match.candidate_facility_id),
            "candidate_agency": match.candidate_agency_code,
            "source_record_id": str(record.id),
            "reason": (
                "Exact normalized name and PSGC, compatible type, different agency. "
                "Not merged automatically; review is required."
            ),
        }
        session.add(
            QualityIssue(
                facility_id=facility.id,
                source_record_id=record.id,
                release_id=release.id,
                issue_code="cross_source_match_candidate",
                severity="info",
                message=(
                    "A possible cross-source match exists. It was not merged automatically; "
                    "review is required."
                ),
                details=details,
                status="open",
            )
        )
