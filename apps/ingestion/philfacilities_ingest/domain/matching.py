"""Deterministic cross-source identity matching and audited merge operations.

The routine path only *proposes* links and applies the narrowly deterministic exact
name + PSGC + address merge. An uncertain candidate remains unmerged and is retried
automatically; explicit accept/reject/merge commands exist for operator
investigation, not as a required approval gate. Every decision is retained with the
algorithm version and evidence.

Scoring/key helpers live in ``matching_scoring``, candidate generation in
``matching_candidates``, and accept/reject/merge resolution (including
relationship remapping) in ``matching_resolution``; all are re-exported here
(redundant-alias style) so every import that worked from this module keeps
working unchanged, with object identity preserved. The school-profile
consolidation, DepEd prefixed-ID merge, and merge undo orchestration stay here.
"""

from __future__ import annotations

import hashlib as hashlib
import math as math
import uuid
from collections import defaultdict
from dataclasses import dataclass as dataclass
from dataclasses import field as field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from philfacilities_core.db.models import Agency as Agency
from philfacilities_core.db.models import AttributeAssertion as AttributeAssertion
from philfacilities_core.db.models import (
    Dataset,
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    FacilitySourceLink,
    MatchCandidate,
    Release,
    SchoolProfile,
    SourceRecord,
)
from philfacilities_core.db.models import FacilityRelationship as FacilityRelationship
from philfacilities_core.db.models import HealthAccreditation as HealthAccreditation
from philfacilities_core.db.models import HealthLicense as HealthLicense
from philfacilities_core.db.models import HealthProfile as HealthProfile
from philfacilities_core.db.models import QualityIssue as QualityIssue
from philfacilities_core.db.models import UtilityProfile as UtilityProfile
from sqlalchemy import func, select
from sqlalchemy import or_ as or_
from sqlalchemy import text as text
from sqlalchemy.orm import Session

from philfacilities_ingest import native as native
from philfacilities_ingest.domain.identity import (
    deped_prefixed_school_id,
    school_name_key,
)
from philfacilities_ingest.domain.identity import normalize_name as normalize_name
from philfacilities_ingest.domain.identity import subtypes_compatible as subtypes_compatible
from philfacilities_ingest.domain.matching_candidates import _current_location as _current_location
from philfacilities_ingest.domain.matching_candidates import (
    _current_locations as _current_locations,
)
from philfacilities_ingest.domain.matching_candidates import _FacilityRef as _FacilityRef
from philfacilities_ingest.domain.matching_candidates import (
    enqueue_cross_source_candidates as enqueue_cross_source_candidates,
)
from philfacilities_ingest.domain.matching_candidates import (
    enqueue_match_candidate as enqueue_match_candidate,
)
from philfacilities_ingest.domain.matching_candidates import (
    generate_geo_match_candidates as generate_geo_match_candidates,
)
from philfacilities_ingest.domain.matching_candidates import (
    generate_match_candidates as generate_match_candidates,
)
from philfacilities_ingest.domain.matching_resolution import _MERGE_MODELS as _MERGE_MODELS
from philfacilities_ingest.domain.matching_resolution import MOVE_TEMP_TABLE as MOVE_TEMP_TABLE
from philfacilities_ingest.domain.matching_resolution import PARENT_OF as PARENT_OF
from philfacilities_ingest.domain.matching_resolution import (
    _append_relationship_merge as _append_relationship_merge,
)
from philfacilities_ingest.domain.matching_resolution import (
    _apply_relationship_plan as _apply_relationship_plan,
)
from philfacilities_ingest.domain.matching_resolution import _audit_key as _audit_key
from philfacilities_ingest.domain.matching_resolution import _earliest_date as _earliest_date
from philfacilities_ingest.domain.matching_resolution import _get_candidate as _get_candidate
from philfacilities_ingest.domain.matching_resolution import (
    _move_children_set as _move_children_set,
)
from philfacilities_ingest.domain.matching_resolution import (
    _plan_relationship_merge as _plan_relationship_merge,
)
from philfacilities_ingest.domain.matching_resolution import (
    _relationship_restore_plan as _relationship_restore_plan,
)
from philfacilities_ingest.domain.matching_resolution import (
    _relationship_row_exists as _relationship_row_exists,
)
from philfacilities_ingest.domain.matching_resolution import (
    _relationship_snapshot as _relationship_snapshot,
)
from philfacilities_ingest.domain.matching_resolution import (
    _resolve_moved_children as _resolve_moved_children,
)
from philfacilities_ingest.domain.matching_resolution import (
    _restore_relationship_merge as _restore_relationship_merge,
)
from philfacilities_ingest.domain.matching_resolution import (
    _restore_relationship_value as _restore_relationship_value,
)
from philfacilities_ingest.domain.matching_resolution import (
    _set_pending_status as _set_pending_status,
)
from philfacilities_ingest.domain.matching_resolution import (
    _verify_moved_rows as _verify_moved_rows,
)
from philfacilities_ingest.domain.matching_resolution import (
    _verify_relationship_merge as _verify_relationship_merge,
)
from philfacilities_ingest.domain.matching_resolution import (
    accept_match_candidate as accept_match_candidate,
)
from philfacilities_ingest.domain.matching_resolution import (
    merge_match_candidate as merge_match_candidate,
)
from philfacilities_ingest.domain.matching_resolution import (
    reject_match_candidate as reject_match_candidate,
)
from philfacilities_ingest.domain.matching_scoring import ACCEPTED as ACCEPTED
from philfacilities_ingest.domain.matching_scoring import ALGORITHM_VERSION as ALGORITHM_VERSION
from philfacilities_ingest.domain.matching_scoring import (
    DEPED_PREFIXED_MATCH_METHOD as DEPED_PREFIXED_MATCH_METHOD,
)
from philfacilities_ingest.domain.matching_scoring import (
    GENERIC_FACILITY_NAMES as GENERIC_FACILITY_NAMES,
)
from philfacilities_ingest.domain.matching_scoring import GEO_MATCH_METHOD as GEO_MATCH_METHOD
from philfacilities_ingest.domain.matching_scoring import MATCH_METHOD as MATCH_METHOD
from philfacilities_ingest.domain.matching_scoring import MERGED as MERGED
from philfacilities_ingest.domain.matching_scoring import PENDING as PENDING
from philfacilities_ingest.domain.matching_scoring import REJECTED as REJECTED
from philfacilities_ingest.domain.matching_scoring import MatchingError as MatchingError
from philfacilities_ingest.domain.matching_scoring import _confidence as _confidence
from philfacilities_ingest.domain.matching_scoring import _decimal as _decimal
from philfacilities_ingest.domain.matching_scoring import _distance_m as _distance_m
from philfacilities_ingest.domain.matching_scoring import _facility_snapshot as _facility_snapshot
from philfacilities_ingest.domain.matching_scoring import _geo_confidence as _geo_confidence
from philfacilities_ingest.domain.matching_scoring import (
    _is_official_dataset as _is_official_dataset,
)
from philfacilities_ingest.domain.matching_scoring import _name_is_specific as _name_is_specific
from philfacilities_ingest.domain.matching_scoring import (
    _subtypes_compatible as _subtypes_compatible,
)
from philfacilities_ingest.domain.matching_scoring import candidate_key as candidate_key

_SCHOOL_PROFILE_FIELDS = (
    "sector",
    "school_management",
    "division",
    "district",
    "legislative_district",
    "settlement_type",
    "offering_classification",
    "offers_es",
    "offers_jhs",
    "offers_shs",
)


def _school_profile_snapshot(profile: SchoolProfile) -> dict[str, Any]:
    return {
        "id": str(profile.id),
        "facility_id": str(profile.facility_id),
        "deped_school_id": profile.deped_school_id,
        **{field: getattr(profile, field) for field in _SCHOOL_PROFILE_FIELDS},
        "source_record_id": str(profile.source_record_id) if profile.source_record_id else None,
    }


def consolidate_school_profiles(
    session: Session,
    facility_id: uuid.UUID,
    *,
    canonical_school_id: str | None = None,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Fill the canonical school profile from duplicate profiles after a merge.

    A merged facility can carry both the six-digit BEIS profile and a prefixed
    seven-digit profile. The six-digit profile remains the primary one; missing
    values are copied from the duplicate without replacing established values
    or changing the primary profile's source record. The returned audit maps
    the canonical profile id to the fields that changed and their previous
    values so an undo can reverse the backfill.
    """

    profiles = list(
        session.scalars(
            select(SchoolProfile)
            .where(SchoolProfile.facility_id == facility_id)
            .order_by(SchoolProfile.valid_from.desc().nullslast(), SchoolProfile.id)
        ).all()
    )
    if len(profiles) < 2:
        return {}
    canonical = next(
        (profile for profile in profiles if profile.deped_school_id == canonical_school_id),
        None,
    )
    if canonical is None:
        canonical = min(
            profiles,
            key=lambda profile: (len(profile.deped_school_id or ""), str(profile.id)),
        )
    changes: dict[str, dict[str, dict[str, Any]]] = {}
    for profile in profiles:
        if profile.id == canonical.id:
            continue
        for attribute_name in _SCHOOL_PROFILE_FIELDS:
            old_value = getattr(canonical, attribute_name)
            new_value = getattr(profile, attribute_name)
            if old_value is None and new_value is not None:
                changes.setdefault(str(canonical.id), {})[attribute_name] = {
                    "old": old_value,
                    "new": new_value,
                }
                setattr(canonical, attribute_name, new_value)
    return changes


def merge_deped_prefixed_duplicates(
    session: Session,
    *,
    dry_run: bool = True,
    limit: int = 100,
    prefixed_school_ids: set[str] | None = None,
    affected_facility_ids: set[uuid.UUID] | None = None,
) -> dict[str, Any]:
    """Merge EBEIS prefixed-ID twin records into the six-digit canonical school.

    The EBEIS result set can emit one school twice: once with the official
    six-digit BEIS ID and once with a one-digit level/school-type prefix (``1``,
    ``2`` or ``3``) in front of that same ID. The prefix is not a separate
    school. Each verified pair gets an explicit accepted match candidate and the
    standard audited merge, so both source records remain linked to the survivor
    and the prefixed twin is retained as a ``merged`` tombstone.
    """

    profiles = list(
        session.scalars(
            select(SchoolProfile).where(
                SchoolProfile.deped_school_id.is_not(None),
                func.length(SchoolProfile.deped_school_id).in_((6, 7)),
            )
        ).all()
    )
    by_id: dict[str, list[SchoolProfile]] = defaultdict(list)
    for profile in profiles:
        if profile.deped_school_id:
            by_id[profile.deped_school_id].append(profile)

    pairs: list[tuple[SchoolProfile, SchoolProfile]] = []
    skipped_ambiguous_base = 0
    for profile in profiles:
        school_id = profile.deped_school_id or ""
        base_id = deped_prefixed_school_id(school_id)
        if not base_id:
            continue
        if prefixed_school_ids is not None and school_id not in prefixed_school_ids:
            continue
        base_profiles = by_id.get(base_id, [])
        if len(base_profiles) != 1:
            skipped_ambiguous_base += 1
            continue
        base_profile = base_profiles[0]
        if base_profile.facility_id == profile.facility_id:
            continue
        pairs.append((profile, base_profile))
    pairs.sort(key=lambda pair: (pair[0].deped_school_id or "", str(pair[0].facility_id)))

    stats: dict[str, Any] = {
        "prefixed_profiles": sum(
            1 for profile in profiles if deped_prefixed_school_id(profile.deped_school_id)
        ),
        "pairs_considered": 0,
        "would_merge": 0,
        "merged": 0,
        "skipped_ambiguous_base": skipped_ambiguous_base,
        "skipped_missing_facility": 0,
        "skipped_not_public": 0,
        "skipped_name_mismatch": 0,
        "skipped_no_source_record": 0,
        "skipped_existing_candidate": 0,
        "skipped_error": 0,
        "errors": [],
        "examples": [],
        "dry_run": dry_run,
        "algorithm_version": ALGORITHM_VERSION,
    }

    facility_ids = {profile.facility_id for pair in pairs for profile in pair}
    facilities = (
        {
            facility.id: facility
            for facility in session.scalars(select(Facility).where(Facility.id.in_(facility_ids)))
        }
        if facility_ids
        else {}
    )

    verified: list[tuple[SchoolProfile, SchoolProfile, Facility, Facility]] = []
    for source_profile, target_profile in pairs:
        source = facilities.get(source_profile.facility_id)
        target = facilities.get(target_profile.facility_id)
        if source is None or target is None:
            stats["skipped_missing_facility"] += 1
            continue
        if (
            source.facility_type != "school"
            or target.facility_type != "school"
            or source.publication_status != "public"
            or target.publication_status != "public"
            or source.record_status == "merged"
        ):
            stats["skipped_not_public"] += 1
            continue
        source_name = school_name_key(source.display_name)
        target_name = school_name_key(target.display_name)
        if not source_name or source_name != target_name:
            stats["skipped_name_mismatch"] += 1
            continue
        verified.append((source_profile, target_profile, source, target))

    source_facility_ids = {source.id for _sp, _tp, source, _target in verified}
    link_rows = (
        session.execute(
            select(FacilitySourceLink, SourceRecord, Release.retrieved_at)
            .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
            .join(Release, Release.id == SourceRecord.release_id)
            .join(Dataset, Dataset.id == Release.dataset_id)
            .where(
                FacilitySourceLink.facility_id.in_(source_facility_ids),
                Dataset.slug.like("deped-ebeis-masterlist-%"),
            )
            .order_by(FacilitySourceLink.facility_id, Release.retrieved_at.desc())
        ).all()
        if source_facility_ids
        else []
    )
    source_record_by_facility: dict[uuid.UUID, SourceRecord] = {}
    for link, record, _retrieved_at in link_rows:
        source_record_by_facility.setdefault(link.facility_id, record)

    reviewer = "system:deped-prefixed-id"
    note = (
        "EBEIS seven-digit prefixed school ID resolves to the official six-digit "
        "BEIS ID with the same normalized school name."
    )
    for source_profile, target_profile, source, target in verified:
        record = source_record_by_facility.get(source.id)
        if record is None:
            stats["skipped_no_source_record"] += 1
            continue
        stats["pairs_considered"] += 1
        key = candidate_key(
            record.id,
            target.id,
            method=DEPED_PREFIXED_MATCH_METHOD,
        )
        existing = session.scalars(
            select(MatchCandidate).where(MatchCandidate.candidate_key == key)
        ).first()
        if existing is not None:
            stats["skipped_existing_candidate"] += 1
            continue
        if dry_run:
            stats["would_merge"] += 1
            if len(stats["examples"]) < 20:
                stats["examples"].append(
                    {
                        "prefixed_school_id": source_profile.deped_school_id,
                        "canonical_school_id": target_profile.deped_school_id,
                        "source_facility_id": str(source.id),
                        "target_facility_id": str(target.id),
                        "source_name": source.display_name,
                        "target_name": target.display_name,
                    }
                )
            continue
        if stats["merged"] >= limit:
            break
        evidence = {
            "reason": note,
            "algorithm": DEPED_PREFIXED_MATCH_METHOD,
            "algorithm_version": ALGORITHM_VERSION,
            "prefixed_school_id": source_profile.deped_school_id,
            "canonical_school_id": target_profile.deped_school_id,
            "normalized_name": school_name_key(source.display_name),
            "source_agency_code": "deped",
            "candidate_agency_code": "deped",
            "name_match": True,
            "source_profile_snapshot": _school_profile_snapshot(source_profile),
            "candidate_profile_snapshot": _school_profile_snapshot(target_profile),
            "source_facility_snapshot": _facility_snapshot(source),
            "candidate_facility_snapshot": _facility_snapshot(target),
        }
        now = datetime.now(UTC)
        candidate = MatchCandidate(
            candidate_key=key,
            source_record_id=record.id,
            source_facility_id=source.id,
            candidate_facility_id=target.id,
            source_agency_code="deped",
            candidate_agency_code="deped",
            match_method=DEPED_PREFIXED_MATCH_METHOD,
            algorithm_version=ALGORITHM_VERSION,
            match_confidence=Decimal("0.999"),
            match_status=ACCEPTED,
            reviewer=reviewer,
            reviewed_at=now,
            review_note=note,
            evidence=evidence,
        )
        session.add(candidate)
        session.flush()
        try:
            merge_match_candidate(session, candidate.id, reviewer=reviewer, note=note)
            backfill = consolidate_school_profiles(
                session,
                target.id,
                canonical_school_id=target_profile.deped_school_id,
            )
            if backfill:
                resolution = dict(candidate.resolution or {})
                resolution["profile_backfill"] = backfill
                candidate.resolution = resolution
            stats["merged"] += 1
            if affected_facility_ids is not None:
                affected_facility_ids.add(target.id)
            if len(stats["examples"]) < 20:
                stats["examples"].append(
                    {
                        "candidate_id": str(candidate.id),
                        "prefixed_school_id": source_profile.deped_school_id,
                        "canonical_school_id": target_profile.deped_school_id,
                        "source_facility_id": str(source.id),
                        "target_facility_id": str(target.id),
                    }
                )
        except MatchingError as exc:
            stats["skipped_error"] += 1
            if len(stats["errors"]) < 20:
                stats["errors"].append(f"{candidate.id}: {exc}")
    return stats


def undo_match_merge(
    session: Session,
    candidate_id: uuid.UUID,
    *,
    reviewer: str,
    note: str | None = None,
) -> MatchCandidate:
    """Undo one applied merge and restore the source facility and its evidence.

    Undo is deliberately strict: every child row recorded during the merge must still
    exist and still belong to the surviving facility. If anything has moved since the
    merge, the operator must resolve that state before retrying rather than guess.
    """

    if not reviewer.strip():
        raise MatchingError("A reviewer is required.")
    candidate = _get_candidate(session, candidate_id, lock=True)
    if candidate.match_status != MERGED:
        raise MatchingError(
            f"Candidate is {candidate.match_status}; only a merged candidate can be undone."
        )
    resolution = candidate.resolution or {}
    if not resolution.get("active"):
        raise MatchingError("This merge has already been undone.")
    moved_ids = resolution.get("moved_ids") or {}
    if not isinstance(moved_ids, dict):
        raise MatchingError("The merge resolution has no restorable child-row audit.")
    if candidate.source_facility_id is None or candidate.candidate_facility_id is None:
        raise MatchingError("The candidate's facilities no longer exist.")
    source = session.get(Facility, candidate.source_facility_id)
    target = session.get(Facility, candidate.candidate_facility_id)
    if source is None or target is None:
        raise MatchingError("The candidate's facilities no longer exist.")
    if source.id == target.id:
        raise MatchingError("Source and candidate facilities are the same record.")
    if source.record_status != "merged":
        raise MatchingError(
            "The source facility is no longer in the merged state; refusing to restore."
        )

    _verify_moved_rows(session, target.id, moved_ids)
    relationship_audit = resolution.get("relationship_merge") or {}
    _verify_relationship_merge(session, relationship_audit)

    # A prefixed-ID merge may have backfilled missing values onto the canonical
    # profile from the duplicate. Reverse only the fields the merge itself
    # changed, and refuse if a later edit has already replaced that value.
    profile_backfill = resolution.get("profile_backfill") or {}
    restored_backfill: dict[str, list[str]] = {}
    for raw_profile_id, fields in profile_backfill.items():
        profile = session.get(SchoolProfile, uuid.UUID(raw_profile_id))
        if profile is None:
            raise MatchingError("A school profile changed after the merge; refusing to restore.")
        for attribute_name, values in fields.items():
            current_value = getattr(profile, attribute_name)
            if current_value != values.get("new"):
                raise MatchingError(
                    "A school profile changed after the merge; refusing to restore."
                )
            setattr(profile, attribute_name, values.get("old"))
            restored_backfill.setdefault(raw_profile_id, []).append(attribute_name)

    now = datetime.now(UTC)
    source_before = _facility_snapshot(source)
    target_before = _facility_snapshot(target)
    restored: dict[str, int] = {}

    for raw_id in moved_ids.get("facility_source_links", []):
        link = session.get(FacilitySourceLink, uuid.UUID(raw_id))
        link.facility_id = source.id
    restored["facility_source_links"] = len(moved_ids.get("facility_source_links", []))

    location_state = resolution.get("location_state_before") or {}
    promotion = resolution.get("location_promotion") or {}
    promoted: FacilityLocation | None = None
    previous: FacilityLocation | None = None
    if promotion:
        promoted = session.get(FacilityLocation, uuid.UUID(promotion["promoted_location_id"]))
        previous = (
            session.get(FacilityLocation, uuid.UUID(promotion["current_location_id"]))
            if promotion.get("current_location_id")
            else None
        )
        if promoted is None or promoted.facility_id != target.id or not promoted.is_current:
            raise MatchingError(
                "The promoted location changed after the merge; refusing to restore."
            )
        if previous is None or previous.facility_id != target.id:
            raise MatchingError(
                "The previous current location moved after the merge; refusing to restore."
            )

    moved_locations: list[tuple[str, FacilityLocation]] = []
    for raw_id in moved_ids.get("facility_locations", []):
        location = session.get(FacilityLocation, uuid.UUID(raw_id))
        if location is None:
            raise MatchingError("A merged location no longer exists; refusing to restore.")
        location.facility_id = source.id
        moved_locations.append((raw_id, location))
    restored["facility_locations"] = len(moved_locations)

    resolved_children, unresolved_children = _resolve_moved_children(session, moved_ids)
    if unresolved_children:
        raise MatchingError(
            "The merge resolution references child rows that no longer exist; refusing to restore."
        )
    for model in _MERGE_MODELS:
        table = _audit_key(model)
        ids = resolved_children.get(model, [])
        for row_id in ids:
            row = session.get(model, row_id)
            if row is None:  # verified above, but stay defensive
                raise MatchingError(
                    "The merge resolution references child rows that no longer exist; "
                    "refusing to restore."
                )
            row.facility_id = source.id
        restored[table] = len(ids)

    if relationship_audit:
        restored["facility_relationships"] = _restore_relationship_merge(
            session, relationship_audit
        )

    # Restore current-location flags in two passes. A moved source location and
    # the survivor's previous current location can both end up current on
    # different facilities, but updating them one at a time can transiently put
    # two current rows on the survivor and trip the partial unique index. Close
    # every involved row first, then apply the recorded states together.
    final_states: dict[uuid.UUID, tuple[bool, date | None]] = {}
    for raw_id, location in moved_locations:
        state = location_state.get(raw_id) or {}
        valid_to = state.get("valid_to")
        final_states[location.id] = (
            bool(state.get("is_current", location.is_current)),
            date.fromisoformat(valid_to) if valid_to else None,
        )
    if promotion and promoted is not None and previous is not None:
        # A promoted row that came from the source already has its pre-merge
        # state above; only a target-owned promoted row needs the recorded
        # pre-promotion state.
        if promoted.id not in final_states:
            valid_to = promotion.get("promoted_valid_to")
            final_states[promoted.id] = (
                bool(promotion.get("promoted_is_current")),
                date.fromisoformat(valid_to) if valid_to else None,
            )
        valid_to = promotion.get("current_valid_to")
        final_states[previous.id] = (
            bool(promotion.get("current_is_current")),
            date.fromisoformat(valid_to) if valid_to else None,
        )
        restored["location_promotion"] = 1
    if final_states:
        involved = list(
            session.scalars(
                select(FacilityLocation)
                .where(FacilityLocation.id.in_(final_states))
                .order_by(FacilityLocation.id)
            ).all()
        )
        for location in involved:
            location.is_current = False
        session.flush()
        for location in involved:
            is_current, valid_to = final_states[location.id]
            location.is_current = is_current
            location.valid_to = valid_to
        # Refuse to create a second current location for any facility.
        current_counts: dict[uuid.UUID, int] = defaultdict(int)
        for location in involved:
            if location.is_current:
                current_counts[location.facility_id] += 1
        duplicate = next(
            (facility_id for facility_id, count in current_counts.items() if count > 1),
            None,
        )
        if duplicate is not None:
            raise MatchingError(
                "Undo would leave more than one current location for a facility; "
                "resolve the location history before retrying."
            )
        session.flush()

    source_snapshot = resolution.get("source_facility_snapshot") or {}
    source.publication_status = source_snapshot.get("publication_status", "internal")
    source.record_status = source_snapshot.get("record_status", "active")
    source.updated_at = now
    target.updated_at = now

    from philfacilities_ingest.domain.fusion import (
        delete_fusions_for_facilities,
    )

    delete_fusions_for_facilities(session, (source.id, target.id))

    session.add(
        FacilityChangeEvent(
            facility_id=source.id,
            change_type="facility_merge_undone",
            attribute_name=None,
            old_value=source_before,
            new_value={"restored_facility_id": str(source.id), "restored_slug": source.slug},
            source_record_id=candidate.source_record_id,
            changed_by=f"review:{reviewer.strip()}",
        )
    )
    session.add(
        FacilityChangeEvent(
            facility_id=target.id,
            change_type="facility_merge_undone",
            attribute_name=None,
            old_value=target_before,
            new_value={
                "restored_source_facility_id": str(source.id),
                "restored_source_slug": source.slug,
            },
            source_record_id=candidate.source_record_id,
            changed_by=f"review:{reviewer.strip()}",
        )
    )

    resolution["active"] = False
    resolution["undone_at"] = now.isoformat()
    resolution["undone_by"] = reviewer.strip()
    resolution["undo_note"] = note
    resolution["restored_counts"] = restored
    if restored_backfill:
        resolution["restored_profile_backfill"] = restored_backfill
    history = list(resolution.get("undo_history") or [])
    history.append(
        {
            "undone_at": now.isoformat(),
            "undone_by": reviewer.strip(),
            "undo_note": note,
            "previous_reviewer": candidate.reviewer,
            "previous_reviewed_at": (
                candidate.reviewed_at.isoformat() if candidate.reviewed_at else None
            ),
            "previous_review_note": candidate.review_note,
        }
    )
    resolution["undo_history"] = history
    candidate.resolution = resolution
    candidate.match_status = ACCEPTED
    candidate.reviewer = reviewer.strip()
    candidate.reviewed_at = now
    candidate.review_note = note
    session.flush()
    return candidate
