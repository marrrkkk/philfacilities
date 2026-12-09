"""Match-candidate recording and clique construction for aggregation.

Extracted from ``aggregation``: the shared match-method constants, candidate
evidence and confidence (``_candidate_evidence``, ``_confidence``), target
choice, existing-candidate acceptance and recording, name-variant and bucket
keys, and the strong-pair clique growth (``_cliques``). ``aggregation``
re-exports every name here so existing imports from that module keep working
unchanged. This module depends on ``aggregation_evidence`` for the
``_Pair``/``_Ref`` snapshots and the auto-merge location score.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from philfacilities_core.db.models import (
    MatchCandidate,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.matching import (
    _facility_snapshot,
    candidate_key,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    AUTO_MIN_LOCATION_SCORE,
    _Pair,
    _Ref,
)

GENERAL_MATCH_METHOD = "facility_identity_evidence_v1"
ALGORITHM_VERSION = "2"
AUTO_REVIEWER = "system:facility-identity-evidence"


MAX_CLUSTER_SIZE = 8


# A ~1.1 km cell plus its neighbours keeps co-located rows comparable even when
# two sources assign them to different cities or barangays.
CELL_BUCKET_DEGREES = 0.01


# Reordered connectors ("Hospital and Maternity" vs "Maternity Hospital") are
# the same name. Dropping only connector words keeps service-unit words such as
# "Birthing Facility" intact so those remain distinct names.
NAME_VARIANT_CONNECTORS = frozenset({"and", "of", "the"})


def _pair_key(left: _Ref, right: _Ref) -> tuple[uuid.UUID, uuid.UUID]:
    return (left.id, right.id) if str(left.id) < str(right.id) else (right.id, left.id)


def _confidence(pair: _Pair) -> Decimal:
    value = 0.90 + 0.04 * pair.name_score + 0.04 * pair.location_score
    if pair.shared_ids:
        value = max(value, 0.985)
    if pair.same_barangay:
        value = max(value, 0.98)
    return Decimal(str(min(value, 0.995))).quantize(Decimal("0.001"))


def _candidate_evidence(pair: _Pair, target: _Ref) -> dict[str, Any]:
    source = pair.left if target is pair.right else pair.right
    reason = (
        "The records share a specific name and point but disagree on facility type; "
        "a reviewer must decide whether they describe the same place."
        if pair.cross_type
        else (
            "Independent name, location and identifier evidence agree; "
            "no conflicting identifiers or places were found."
        )
    )
    return {
        "reason": reason,
        "algorithm": GENERAL_MATCH_METHOD,
        "algorithm_version": ALGORITHM_VERSION,
        "cross_type": pair.cross_type,
        "name_score": pair.name_score,
        "name_reason": pair.name_reason,
        "normalized_name": source.name_key,
        "candidate_normalized_name": target.name_key,
        "location_score": pair.location_score,
        "location_reason": pair.location_reason,
        "city_code": source.city_code or target.city_code,
        "barangay_code": source.barangay_code or target.barangay_code,
        "city_code_derived": source.city_code_derived or target.city_code_derived,
        "barangay_code_derived": (source.barangay_code_derived or target.barangay_code_derived),
        "same_city": pair.same_city,
        "same_barangay": pair.same_barangay,
        "shared_address_tokens": pair.shared_address_tokens,
        "distance_m": round(pair.distance_m, 1) if pair.distance_m is not None else None,
        "conflicting_location": pair.conflicting_location,
        "conflicting_ids": pair.conflicting_ids,
        "shared_official_ids": pair.shared_ids,
        "official_source": source.official or target.official,
        "source_agency_codes": sorted(source.agency_codes),
        "candidate_agency_codes": sorted(target.agency_codes),
        "source_datasets": sorted(source.dataset_slugs),
        "candidate_datasets": sorted(target.dataset_slugs),
        "source_facility_type": source.facility.facility_type,
        "candidate_facility_type": target.facility.facility_type,
        "facility_type": target.facility.facility_type,
        "note": pair.note,
        "source_facility_snapshot": _facility_snapshot(source.facility),
        "candidate_facility_snapshot": _facility_snapshot(target.facility),
    }


def _choose_target(refs: list[_Ref]) -> _Ref:
    return min(
        refs,
        key=lambda ref: (
            not ref.official,
            -(len(ref.deped_ids) + len(ref.doh_ids) + len(ref.doe_ids)),
            -len(ref.links),
            ref.facility.created_at,
            str(ref.facility.id),
        ),
    )


def _existing_candidate(
    session: Session,
    source_facility_id: uuid.UUID,
    target_facility_id: uuid.UUID,
) -> MatchCandidate | None:
    candidates = list(
        session.scalars(
            select(MatchCandidate)
            .where(
                MatchCandidate.source_facility_id == source_facility_id,
                MatchCandidate.candidate_facility_id == target_facility_id,
            )
            .order_by(MatchCandidate.created_at.desc())
        ).all()
    )
    for status in ("accepted", "pending", "merged", "rejected"):
        for candidate in candidates:
            if candidate.match_status == status:
                return candidate
    return candidates[0] if candidates else None


def _accept_existing_candidate(
    session: Session,
    candidate: MatchCandidate,
    pair: _Pair,
    target: _Ref,
) -> bool:
    """Promote an already-queued candidate when fresh evidence is conclusive.

    A rejected merge is a human decision and is never overridden. A merged one
    means the pair was already consolidated. A pending candidate is accepted in
    place, keeping its original key and evidence for audit.
    """

    if candidate.match_status in {"merged", "rejected"}:
        return False
    if candidate.match_status == "pending":
        evidence = dict(candidate.evidence or {})
        evidence["facility_identity_evidence"] = _candidate_evidence(pair, target)
        candidate.evidence = evidence
        candidate.match_status = "accepted"
        candidate.match_confidence = max(
            candidate.match_confidence or Decimal("0"), _confidence(pair)
        )
        candidate.reviewer = AUTO_REVIEWER
        candidate.reviewed_at = datetime.now(UTC)
        candidate.review_note = pair.note
        session.flush()
    return True


def _source_link_for_target(source: _Ref, target: _Ref) -> tuple | None:
    for link in source.links:
        if link[1] not in target.agency_codes:
            return link
    return source.links[0] if source.links else None


def _record_candidate(
    session: Session,
    *,
    source: _Ref,
    target: _Ref,
    pair: _Pair,
    accepted: bool,
    reviewer: str | None,
) -> MatchCandidate | None:
    chosen = _source_link_for_target(source, target)
    if chosen is None:
        return None
    record_id, agency_code, _dataset_slug, _authority_level = chosen
    key = candidate_key(
        record_id,
        target.id,
        method=GENERAL_MATCH_METHOD,
        algorithm_version=ALGORITHM_VERSION,
    )
    if (
        session.scalars(select(MatchCandidate).where(MatchCandidate.candidate_key == key)).first()
        is not None
    ):
        return None
    now = datetime.now(UTC)
    candidate = MatchCandidate(
        candidate_key=key,
        source_record_id=record_id,
        source_facility_id=source.id,
        candidate_facility_id=target.id,
        source_agency_code=agency_code,
        candidate_agency_code=next(
            (code for code in sorted(target.agency_codes) if code != agency_code),
            next(iter(sorted(target.agency_codes)), None),
        ),
        match_method=GENERAL_MATCH_METHOD,
        algorithm_version=ALGORITHM_VERSION,
        match_confidence=_confidence(pair),
        match_status="accepted" if accepted else "pending",
        reviewer=reviewer if accepted else None,
        reviewed_at=now if accepted else None,
        review_note=pair.note if accepted else None,
        evidence=_candidate_evidence(pair, target),
    )
    session.add(candidate)
    session.flush()
    return candidate


def _name_variant_key(name_key: str) -> str:
    """A name key that ignores connector-word order but keeps service words."""

    tokens = sorted(token for token in name_key.split() if token not in NAME_VARIANT_CONNECTORS)
    return " ".join(tokens) if len(tokens) >= 2 else ""


def _bucket_keys(ref: _Ref) -> set[tuple[str, Any]]:
    """Return comparison buckets for a facility.

    Names repeat across the country (``Mercury Drug`` has over a thousand
    rows), so large name groups are bucketed instead of compared exhaustively.
    A facility is placed in both its city bucket and the point cells around its
    coordinate. The coordinate bucket is essential: two sources can assign the
    same site to different cities or barangays, and a city-only bucket would
    never compare them even when their points are metres apart.
    """

    keys: set[tuple[str, Any]] = set()
    if ref.city_code:
        keys.add(("city", ref.city_code))
    latitude = ref.location.latitude
    longitude = ref.location.longitude
    if latitude is not None and longitude is not None:
        row = round(float(latitude) / CELL_BUCKET_DEGREES)
        column = round(float(longitude) / CELL_BUCKET_DEGREES)
        for row_offset in (-1, 0, 1):
            for column_offset in (-1, 0, 1):
                keys.add(
                    (
                        "cell",
                        (row + row_offset, column + column_offset),
                    )
                )
    if not keys:
        keys.add(("unlocated", None))
    return keys


def _auto_pair(pair: _Pair) -> bool:
    """Whether a pair is eligible for automatic consolidation at all."""

    return pair.auto_eligible and not pair.cross_type


def _strong_pair(pair: _Pair) -> bool:
    """Whether a pair has more than same-city name agreement.

    A shared official identifier, the same barangay, an address match, or a
    point within 250 m. Exact names in the same city alone are normally not
    enough, because chains and branches legitimately share both. The exception
    is an address-only official row whose address independently confirms the
    mapped city or street.
    """

    return pair.shared_ids or pair.location_score >= AUTO_MIN_LOCATION_SCORE or pair.locality_bridge


def _pair_score(pair: _Pair) -> float:
    return pair.name_score + pair.location_score


def _ref_rank(ref: _Ref) -> tuple:
    """Order surviving targets: official, most identifiers, most links, oldest."""

    return (
        not ref.official,
        -(len(ref.deped_ids) + len(ref.doh_ids) + len(ref.doe_ids)),
        -len(ref.links),
        ref.facility.created_at,
        str(ref.facility.id),
    )


def _cliques(pairs: list[_Pair]) -> list[list[_Ref]]:
    """Return disjoint cliques that each contain at least one strong pair.

    A duplicate cluster is merged only when every pair inside it is eligible and
    the cluster contains a strong identity bridge. Requiring a complete
    connection component instead would let one conflicting record (for example
    a co-located laboratory with a different official code) block the confirmed
    duplicates around it.

    Each clique is grown from a strong pair so a large weak city-only group
    cannot consume the strong evidence and prevent the supported merge.
    """

    adjacency: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    edge_by_key: dict[tuple[uuid.UUID, uuid.UUID], _Pair] = {}
    refs: dict[uuid.UUID, _Ref] = {}
    strong_edges: list[_Pair] = []
    for pair in pairs:
        if not _auto_pair(pair):
            continue
        adjacency[pair.left.id].add(pair.right.id)
        adjacency[pair.right.id].add(pair.left.id)
        edge_by_key[_pair_key(pair.left, pair.right)] = pair
        refs[pair.left.id] = pair.left
        refs[pair.right.id] = pair.right
        if _strong_pair(pair):
            strong_edges.append(pair)

    remaining = set(adjacency)
    cliques: list[list[_Ref]] = []
    while remaining:
        best: list[uuid.UUID] = []
        best_score: tuple[float, float] | None = None
        for edge in sorted(
            (
                edge
                for edge in strong_edges
                if edge.left.id in remaining and edge.right.id in remaining
            ),
            key=_pair_score,
            reverse=True,
        ):
            clique = [edge.left.id, edge.right.id]
            candidates = set.intersection(*(adjacency[ref_id] for ref_id in clique))
            candidates &= remaining
            while candidates and len(clique) < MAX_CLUSTER_SIZE:
                chosen = min(
                    candidates,
                    key=lambda ref_id: (
                        -min(
                            _pair_score(edge_by_key[_pair_key(refs[ref_id], refs[other])])
                            for other in clique
                        ),
                        -len(adjacency[ref_id] & candidates),
                        _ref_rank(refs[ref_id]),
                    ),
                )
                clique.append(chosen)
                candidates &= adjacency[chosen]
            score = (
                float(len(clique)),
                sum(
                    _pair_score(edge_by_key[_pair_key(refs[ref_id], refs[other])])
                    for index, ref_id in enumerate(clique)
                    for other in clique[index + 1 :]
                ),
            )
            if best_score is None or score > best_score:
                best = clique
                best_score = score
        if len(best) < 2:
            break
        cliques.append([refs[ref_id] for ref_id in best])
        remaining -= set(best)
    return cliques
