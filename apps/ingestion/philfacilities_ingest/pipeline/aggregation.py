"""General evidence-based facility aggregation for every facility type.

The exact matcher asks whether two rows have the same name and PSGC. Real
sources describe the same place with slightly different names (``St.`` vs
``Saint``, with or without ``Inc.``) and often have no PSGC at all. This module
scores independent identity dimensions instead:

* a canonical name key and a conservative name similarity;
* city, barangay, address and coordinate agreement;
* official identifiers already stored in school, health or utility profiles;
* source authority and agency independence.

Only a mutually compatible clique of strong pairs is merged automatically: every
pair must be eligible, and at least one must share an official identifier or
strong location evidence. Anything ambiguous becomes a pending candidate for
review. The fusion module remains responsible for combining attributes and
retaining every source claim on the surviving facility.

Administrative (PSGC) resolution lives in ``aggregation_admin``, refs
loading in ``aggregation_refs``, evidence scoring in
``aggregation_evidence``, candidate/clique construction in
``aggregation_candidates``, and pending-candidate resolution in
``aggregation_pending``; all are re-exported here (redundant-alias style)
so every import that worked from this module keeps working unchanged, with
object identity preserved.
"""

from __future__ import annotations

import uuid
from collections import Counter as Counter
from collections import defaultdict
from datetime import UTC as UTC
from datetime import date, datetime
from decimal import Decimal as Decimal
from typing import Any

from philfacilities_core.db.models import (
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
)
from philfacilities_core.db.models import (
    MatchCandidate as MatchCandidate,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.matching import (
    MatchingError,
    _distance_m,
    merge_match_candidate,
)
from philfacilities_ingest.domain.matching import (
    _facility_snapshot as _facility_snapshot,
)
from philfacilities_ingest.domain.matching import (
    accept_match_candidate as accept_match_candidate,
)
from philfacilities_ingest.domain.matching import (
    candidate_key as candidate_key,
)
from philfacilities_ingest.domain.matching import (
    reject_match_candidate as reject_match_candidate,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _BARANGAY_TOKEN_ALIASES as _BARANGAY_TOKEN_ALIASES,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _CITY_SPELLING_ALIASES as _CITY_SPELLING_ALIASES,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _REGION_SHORT_ALIASES as _REGION_SHORT_ALIASES,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _SAINT_ALIASES as _SAINT_ALIASES,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _SUB_CITY_PREFIXES as _SUB_CITY_PREFIXES,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _AdminIndex as _AdminIndex,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _barangay_aliases as _barangay_aliases,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _city_aliases as _city_aliases,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _city_codes_in_text as _city_codes_in_text,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _city_from_address as _city_from_address,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _load_admin_index as _load_admin_index,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _mentions_admin_name as _mentions_admin_name,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _resolve_barangay_code as _resolve_barangay_code,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _resolve_city_code as _resolve_city_code,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    ALGORITHM_VERSION as ALGORITHM_VERSION,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    AUTO_REVIEWER as AUTO_REVIEWER,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    CELL_BUCKET_DEGREES as CELL_BUCKET_DEGREES,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    GENERAL_MATCH_METHOD as GENERAL_MATCH_METHOD,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    MAX_CLUSTER_SIZE as MAX_CLUSTER_SIZE,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    NAME_VARIANT_CONNECTORS as NAME_VARIANT_CONNECTORS,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _accept_existing_candidate as _accept_existing_candidate,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _auto_pair as _auto_pair,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _bucket_keys as _bucket_keys,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _candidate_evidence as _candidate_evidence,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _choose_target as _choose_target,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _cliques as _cliques,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _confidence as _confidence,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _existing_candidate as _existing_candidate,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _name_variant_key as _name_variant_key,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _pair_key as _pair_key,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _pair_score as _pair_score,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _record_candidate as _record_candidate,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _ref_rank as _ref_rank,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _source_link_for_target as _source_link_for_target,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _strong_pair as _strong_pair,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _ADMIN_ADDRESS_WORDS as _ADMIN_ADDRESS_WORDS,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _LOCATION_PRECISIONS as _LOCATION_PRECISIONS,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _STREET_ADDRESS_MARKERS as _STREET_ADDRESS_MARKERS,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    AUTO_MIN_LOCATION_SCORE as AUTO_MIN_LOCATION_SCORE,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    AUTO_MIN_NAME_SCORE as AUTO_MIN_NAME_SCORE,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    CITY_ONLY_LOCATION_SCORE as CITY_ONLY_LOCATION_SCORE,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    CONFLICTING_POINT_DISTANCE_M as CONFLICTING_POINT_DISTANCE_M,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    INSTITUTION_MAP_AMENITIES as INSTITUTION_MAP_AMENITIES,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    MAP_DERIVED_PRECISIONS as MAP_DERIVED_PRECISIONS,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    OSM_EDUCATION_DATASET as OSM_EDUCATION_DATASET,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    SAME_AGENCY_MAP_POINT_DISTANCE_M as SAME_AGENCY_MAP_POINT_DISTANCE_M,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    SAME_AGENCY_POINT_DISTANCE_M as SAME_AGENCY_POINT_DISTANCE_M,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _conflicting_location as _conflicting_location,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _different_agencies as _different_agencies,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _evaluate_pair as _evaluate_pair,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _has_map_derived_precision as _has_map_derived_precision,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _has_street_marker as _has_street_marker,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _id_evidence as _id_evidence,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _location_evidence as _location_evidence,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _official_map_locality_bridge as _official_map_locality_bridge,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _Pair as _Pair,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _Ref as _Ref,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _same_agency_duplicate as _same_agency_duplicate,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    _street_address_tokens as _street_address_tokens,
)
from philfacilities_ingest.pipeline.aggregation_pending import (
    _pending_rejection_reason as _pending_rejection_reason,
)
from philfacilities_ingest.pipeline.aggregation_pending import (
    resolve_pending_match_candidates as resolve_pending_match_candidates,
)
from philfacilities_ingest.pipeline.aggregation_refs import (
    _GENERIC_DISPLAY_NAMES as _GENERIC_DISPLAY_NAMES,
)
from philfacilities_ingest.pipeline.aggregation_refs import (
    _attach_identifiers as _attach_identifiers,
)
from philfacilities_ingest.pipeline.aggregation_refs import (
    _chunks as _chunks,
)
from philfacilities_ingest.pipeline.aggregation_refs import (
    _load_refs as _load_refs,
)
from philfacilities_ingest.pipeline.aggregation_refs import (
    _load_structured_school_admin as _load_structured_school_admin,
)

# Small name groups are compared exhaustively. Bucketing is only needed to keep
# prolific generic names (pharmacies, barangay halls) tractable.
ALL_PAIRS_GROUP_MAX = 64


# Cross-type duplicates are only proposed as review candidates, never merged
# automatically. The point threshold is deliberately tighter than the same-type
# gate because the type evidence disagrees.
CROSS_TYPE_MAX_DISTANCE_M = 50.0


_PRECISION_RANK = {
    "gps_verified": 6,
    "field_verified": 6,
    "surveyed": 6,
    "source_gps": 5,
    "map_geocoded": 4,
    "barangay_centroid": 2,
}


def _location_rank(location: FacilityLocation) -> tuple[int, datetime, str]:
    if location.latitude is None or location.longitude is None:
        # An address-only row can be more precise than a barangay centroid.
        return (3, location.created_at, str(location.id))
    return (
        _PRECISION_RANK.get(location.precision or "unknown", 1),
        location.created_at,
        str(location.id),
    )


def promote_best_location(
    session: Session,
    facility_id: uuid.UUID,
    *,
    reviewer: str,
) -> dict[str, Any] | None:
    """Promote the most precise available point to the current location.

    Merging moves the other source's coordinate row to the survivor, but the
    survivor's old address-only row can remain current. The promoted row keeps
    its own source record; the demoted row keeps its provenance and is closed
    with ``valid_to``. The returned audit is attached to the merge resolution so
    undo can reverse the promotion.
    """

    locations = list(
        session.scalars(
            select(FacilityLocation).where(FacilityLocation.facility_id == facility_id)
        ).all()
    )
    if len(locations) < 2:
        return None
    current = next((location for location in locations if location.is_current), None)

    best = max(locations, key=_location_rank)
    if current is not None and best.id == current.id:
        return None
    if current is not None and _location_rank(best)[0] <= _location_rank(current)[0]:
        return None
    before = {
        "current_location_id": str(current.id) if current else None,
        "current_is_current": current.is_current if current else None,
        "current_valid_to": current.valid_to.isoformat() if current and current.valid_to else None,
        "promoted_location_id": str(best.id),
        "promoted_is_current": best.is_current,
        "promoted_valid_to": best.valid_to.isoformat() if best.valid_to else None,
    }
    if current is not None:
        current.is_current = False
        current.valid_to = date.today()
        session.flush()
    best.is_current = True
    best.valid_to = None
    session.add(
        FacilityChangeEvent(
            facility_id=facility_id,
            change_type="location_promoted",
            attribute_name="current_location",
            old_value={"location_id": before["current_location_id"]},
            new_value={
                "location_id": str(best.id),
                "precision": best.precision,
                "method": best.method,
            },
            changed_by=f"review:{reviewer}",
        )
    )
    session.flush()
    return before


def consolidate_facilities(
    session: Session,
    *,
    dry_run: bool = True,
    limit: int = 100,
    include_synthetic: bool = False,
    pending_limit: int = 500,
    example_limit: int = 20,
    affected_facility_ids: set[uuid.UUID] | None = None,
    facility_type: str | None = None,
    commit_every: int | None = None,
    defer_fusion: bool = False,
    merged_facility_ids: set[uuid.UUID] | None = None,
) -> dict[str, Any]:
    """Merge complete evidence clusters and queue ambiguous candidates.

    ``commit_every`` commits the completed merges periodically so a long pass
    keeps its work if interrupted. ``defer_fusion`` skips the per-merge fusion
    invalidation and lets the caller rebuild derived rows once at the end; the
    retired source IDs are collected in ``merged_facility_ids`` so that pass can
    clean their stale rows.
    """

    admin = _load_admin_index(session)
    refs = _load_refs(
        session,
        admin,
        include_synthetic=include_synthetic,
        facility_type=facility_type,
    )
    if facility_type is not None:
        refs = {
            ref_id: ref
            for ref_id, ref in refs.items()
            if ref.facility.facility_type == facility_type
        }
    _attach_identifiers(session, refs)

    exact_groups: dict[tuple[str, str], list[_Ref]] = defaultdict(list)
    token_groups: dict[tuple[str, str], list[_Ref]] = defaultdict(list)
    variant_groups: dict[tuple[str, str], list[_Ref]] = defaultdict(list)
    all_exact_groups: dict[str, list[_Ref]] = defaultdict(list)
    all_token_groups: dict[str, list[_Ref]] = defaultdict(list)
    for ref in refs.values():
        if not ref.name_key:
            continue
        exact_groups[(ref.facility.facility_type, ref.name_key)].append(ref)
        token_groups[(ref.facility.facility_type, ref.token_key)].append(ref)
        if ref.specific and not ref.generic:
            variant_key = _name_variant_key(ref.name_key)
            if variant_key:
                variant_groups[(ref.facility.facility_type, variant_key)].append(ref)
            all_exact_groups[ref.name_key].append(ref)
            all_token_groups[ref.token_key].append(ref)

    pairs: dict[tuple[uuid.UUID, uuid.UUID], _Pair] = {}
    groups_considered = 0

    def evaluate_group(
        group: list[_Ref],
        *,
        allow_type_mismatch: bool,
        cross_type_only: bool,
    ) -> None:
        nonlocal groups_considered
        if len(group) < 2:
            return
        if len(group) <= ALL_PAIRS_GROUP_MAX:
            buckets = [group]
        else:
            bucket_map: dict[tuple[str, Any], list[_Ref]] = defaultdict(list)
            for ref in group:
                for bucket_key in _bucket_keys(ref):
                    bucket_map[bucket_key].append(ref)
            buckets = [bucket for bucket in bucket_map.values() if len(bucket) >= 2]
        for bucket in buckets:
            if len(bucket) < 2:
                continue
            groups_considered += 1
            ordered = sorted(bucket, key=lambda ref: (ref.facility.created_at, str(ref.id)))
            for index, left in enumerate(ordered):
                for right in ordered[index + 1 :]:
                    key = _pair_key(left, right)
                    if key in pairs:
                        continue
                    pair = _evaluate_pair(
                        left,
                        right,
                        admin,
                        allow_type_mismatch=allow_type_mismatch,
                    )
                    if pair is None:
                        continue
                    if cross_type_only and not pair.cross_type:
                        continue
                    pairs[key] = pair

    for group in (
        list(exact_groups.values()) + list(token_groups.values()) + list(variant_groups.values())
    ):
        evaluate_group(group, allow_type_mismatch=False, cross_type_only=False)
    for group in list(all_exact_groups.values()) + list(all_token_groups.values()):
        if len({ref.facility.facility_type for ref in group}) < 2:
            continue
        evaluate_group(group, allow_type_mismatch=True, cross_type_only=True)

    parent: dict[uuid.UUID, uuid.UUID] = {ref_id: ref_id for ref_id in refs}

    def find(value: uuid.UUID) -> uuid.UUID:
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value

    def union(left: uuid.UUID, right: uuid.UUID) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    auto_pairs = [pair for pair in pairs.values() if pair.auto_eligible]
    mergeable_pairs = [pair for pair in auto_pairs if _auto_pair(pair)]
    for pair in mergeable_pairs:
        union(pair.left.id, pair.right.id)

    components: dict[uuid.UUID, list[_Pair]] = defaultdict(list)
    for pair in mergeable_pairs:
        components[find(pair.left.id)].append(pair)

    stats: dict[str, Any] = {
        "facilities_scanned": len(refs),
        "groups_considered": groups_considered,
        "pairs_considered": len(pairs),
        "auto_pairs": len(auto_pairs),
        "mergeable_pairs": len(mergeable_pairs),
        "components_considered": len(components),
        "clusters_accepted": 0,
        "clusters_rejected": 0,
        "merged": 0,
        "would_merge": 0,
        "pending_created": 0,
        "skipped_existing": 0,
        "skipped_cluster_incomplete": 0,
        "skipped_limit": 0,
        "skipped_error": 0,
        "errors": [],
        "examples": [],
        "dry_run": dry_run,
        "algorithm_version": ALGORITHM_VERSION,
    }

    merged_facilities: set[uuid.UUID] = set()
    merges_since_commit = 0
    for component_pairs in components.values():
        component_cliques = _cliques(component_pairs)
        if not component_cliques:
            stats["clusters_rejected"] += 1
            stats["skipped_cluster_incomplete"] += 1
            continue
        edge_by_key = {_pair_key(pair.left, pair.right): pair for pair in component_pairs}
        component_refs: dict[uuid.UUID, _Ref] = {}
        for pair in component_pairs:
            component_refs[pair.left.id] = pair.left
            component_refs[pair.right.id] = pair.right

        # One address-only official row can confirm a mapped place, but it
        # cannot choose between two mapped places that are far apart. Look at
        # the whole component, not just the proposed clique, so an ambiguous
        # official row cannot silently merge with one of its branches.
        ambiguous_officials: set[uuid.UUID] = set()
        for ref in component_refs.values():
            if not ref.official or ref.location.latitude is not None:
                continue
            mapped = []
            for other in component_refs.values():
                if other.id == ref.id:
                    continue
                edge = edge_by_key.get(_pair_key(ref, other))
                if edge is not None and edge.locality_bridge:
                    mapped.append(other)
            for index, left in enumerate(mapped):
                for right in mapped[index + 1 :]:
                    distance = _distance_m(left.location, right.location)
                    if distance is None or distance > 250:
                        ambiguous_officials.add(ref.id)

        for clique_refs in component_cliques:
            if any(ref.id in ambiguous_officials for ref in clique_refs):
                stats["clusters_rejected"] += 1
                stats["skipped_cluster_incomplete"] += 1
                continue
            if any(ref.id in merged_facilities for ref in clique_refs):
                continue
            if not dry_run and stats["merged"] >= limit:
                # The batch is full; report the remaining clusters instead of
                # silently counting them as accepted.
                stats["skipped_limit"] += 1
                continue
            target = _choose_target(clique_refs)
            stats["clusters_accepted"] += 1
            merged_before = stats["merged"]
            for source in clique_refs:
                if source.id == target.id:
                    continue
                pair = edge_by_key.get(_pair_key(source, target))
                if pair is None:
                    continue
                existing = _existing_candidate(session, source.id, target.id)
                if existing is not None and existing.match_status in {"merged", "rejected"}:
                    stats["skipped_existing"] += 1
                    continue
                if len(stats["examples"]) < example_limit:
                    stats["examples"].append(
                        {
                            "source_facility_id": str(source.id),
                            "target_facility_id": str(target.id),
                            "source_name": source.facility.display_name,
                            "target_name": target.facility.display_name,
                            "facility_type": source.facility.facility_type,
                            "source_city": source.city_name or source.city_code,
                            "target_city": target.city_name or target.city_code,
                            "source_barangay": source.barangay_name or source.barangay_code,
                            "target_barangay": target.barangay_name or target.barangay_code,
                            "name_score": pair.name_score,
                            "name_reason": pair.name_reason,
                            "location_score": pair.location_score,
                            "location_reason": pair.location_reason,
                            "distance_m": pair.distance_m,
                            "shared_address_tokens": pair.shared_address_tokens,
                            "shared_official_ids": pair.shared_ids,
                            "same_city": pair.same_city,
                            "same_barangay": pair.same_barangay,
                            "confidence": str(_confidence(pair)),
                        }
                    )
                if dry_run:
                    stats["would_merge"] += 1
                    continue
                if stats["merged"] >= limit:
                    continue
                if existing is not None:
                    if not _accept_existing_candidate(session, existing, pair, target):
                        stats["skipped_existing"] += 1
                        continue
                    candidate = existing
                else:
                    candidate = _record_candidate(
                        session,
                        source=source,
                        target=target,
                        pair=pair,
                        accepted=True,
                        reviewer=AUTO_REVIEWER,
                    )
                    if candidate is None:
                        stats["skipped_existing"] += 1
                        continue
                try:
                    merge_match_candidate(
                        session,
                        candidate.id,
                        reviewer=AUTO_REVIEWER,
                        note=(
                            "Independent name, location and identifier evidence; "
                            "every pair in the merged cluster agrees and no places "
                            "or official identifiers conflict."
                        ),
                        invalidate_fusions=not defer_fusion,
                    )
                    promotion = promote_best_location(session, target.id, reviewer=AUTO_REVIEWER)
                    if promotion:
                        resolution = dict(candidate.resolution or {})
                        resolution["location_promotion"] = promotion
                        candidate.resolution = resolution
                    stats["merged"] += 1
                    merged_facilities.add(source.id)
                    if merged_facility_ids is not None:
                        merged_facility_ids.add(source.id)
                    if affected_facility_ids is not None:
                        affected_facility_ids.add(target.id)
                except MatchingError as exc:
                    stats["skipped_error"] += 1
                    if len(stats["errors"]) < 20:
                        stats["errors"].append(f"{candidate.id}: {exc}")
            merged_facilities.add(target.id)
            merges_since_commit += stats["merged"] - merged_before
            if (
                not dry_run
                and commit_every is not None
                and commit_every > 0
                and merges_since_commit >= commit_every
            ):
                session.commit()
                merges_since_commit = 0

    if not dry_run and stats["pending_created"] < pending_limit:
        for pair in pairs.values():
            if pair.auto_eligible:
                continue
            if pair.cross_type:
                # Cross-type evidence is review-only. Require a specific name,
                # a co-located point, and one official and one non-official
                # source before asking a reviewer.
                if pair.name_score < AUTO_MIN_NAME_SCORE:
                    continue
                if pair.distance_m is None or pair.distance_m > CROSS_TYPE_MAX_DISTANCE_M:
                    continue
                if pair.conflicting_ids or pair.conflicting_location:
                    continue
                if (
                    not pair.left.specific
                    or not pair.right.specific
                    or pair.left.generic
                    or pair.right.generic
                ):
                    continue
                if pair.left.official == pair.right.official:
                    continue
                if pair.left.official:
                    source, target = pair.right, pair.left
                else:
                    source, target = pair.left, pair.right
            else:
                if pair.name_score < AUTO_MIN_NAME_SCORE or not pair.same_city:
                    continue
                if pair.conflicting_ids or pair.conflicting_location:
                    continue
                source, target = pair.left, pair.right
            if source.id in merged_facilities or target.id in merged_facilities:
                continue
            if (
                session.get(Facility, source.id).record_status == "merged"
                or session.get(Facility, target.id).record_status == "merged"
            ):
                continue
            if (
                _existing_candidate(session, source.id, target.id) is not None
                or _existing_candidate(session, target.id, source.id) is not None
            ):
                continue
            if stats["pending_created"] >= pending_limit:
                break
            candidate = _record_candidate(
                session,
                source=source,
                target=target,
                pair=pair,
                accepted=False,
                reviewer=None,
            )
            if candidate is not None:
                stats["pending_created"] += 1
    return stats
