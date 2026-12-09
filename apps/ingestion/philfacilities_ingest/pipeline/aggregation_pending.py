"""Pending match-candidate resolution for facility aggregation.

Extracted from ``aggregation``: resolving the pending queue against current
evidence (``resolve_pending_match_candidates`` and its
``_pending_rejection_reason``). ``aggregation`` re-exports both names so
existing imports from that module keep working unchanged. This module depends
on ``aggregation_admin`` for PSGC resolution, on ``aggregation_evidence`` for
pair evaluation, on ``aggregation_refs`` for refs loading, and on
``aggregation_candidates`` for the auto-merge pair checks.
"""

from __future__ import annotations

import uuid
from collections import Counter
from typing import Any

from philfacilities_core.db.models import (
    Facility,
    MatchCandidate,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.matching import (
    MatchingError,
    accept_match_candidate,
    merge_match_candidate,
    reject_match_candidate,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _load_admin_index,
)
from philfacilities_ingest.pipeline.aggregation_candidates import (
    _auto_pair,
    _choose_target,
    _strong_pair,
)
from philfacilities_ingest.pipeline.aggregation_evidence import (
    AUTO_MIN_LOCATION_SCORE,
    _evaluate_pair,
    _Pair,
)
from philfacilities_ingest.pipeline.aggregation_refs import (
    _load_refs,
)


def _pending_rejection_reason(pair: _Pair) -> str:
    if pair.conflicting_ids:
        return "conflicting official identifiers"
    if pair.conflicting_location:
        return "address or coordinates point to different places"
    if pair.location_score < AUTO_MIN_LOCATION_SCORE:
        return "same-city name agreement only; no strong location or identifier bridge"
    return f"not automatically mergeable: {pair.note}"


def resolve_pending_match_candidates(
    session: Session,
    *,
    dry_run: bool = True,
    limit: int = 10_000,
    reviewer: str = "system:match-candidate-resolution",
    example_limit: int = 20,
) -> dict[str, Any]:
    """Resolve the pending queue against current evidence.

    A candidate is merged only when the pair still meets the automatic
    consolidation rule and the candidate's target is the preferred survivor.
    Stale, cross-type, conflicting and weak pairs are rejected with a reason so
    the queue cannot grow without bound. Rejection is terminal and prevents the
    same pair from being queued again for this algorithm version.
    """

    if not reviewer.strip():
        raise MatchingError("A reviewer is required to resolve pending candidates.")

    stats: dict[str, Any] = {
        "candidates_scanned": 0,
        "merged": 0,
        "would_merge": 0,
        "rejected": 0,
        "would_reject": 0,
        "skipped_not_public": 0,
        "by_reason": {},
        "examples": [],
        "dry_run": dry_run,
    }
    rows = session.execute(
        select(
            MatchCandidate.id,
            MatchCandidate.source_facility_id,
            MatchCandidate.candidate_facility_id,
        )
        .where(MatchCandidate.match_status == "pending")
        .order_by(MatchCandidate.created_at, MatchCandidate.id)
        .limit(limit)
    ).all()
    if not rows:
        return stats

    facility_ids = {
        facility_id
        for _candidate_id, source_id, target_id in rows
        for facility_id in (source_id, target_id)
        if facility_id is not None
    }
    facilities = {
        facility.id: facility
        for facility in session.scalars(select(Facility).where(Facility.id.in_(facility_ids))).all()
    }
    admin = _load_admin_index(session)
    refs = _load_refs(
        session,
        admin,
        include_synthetic=True,
        facility_ids=facility_ids,
    )
    reasons: Counter[str] = Counter()

    def add_example(
        candidate_id: uuid.UUID,
        action: str,
        reason: str | None,
        source: Facility | None,
        target: Facility | None,
    ) -> None:
        if len(stats["examples"]) >= example_limit:
            return
        stats["examples"].append(
            {
                "candidate_id": str(candidate_id),
                "action": action,
                "reason": reason,
                "source_facility_id": str(source.id) if source else None,
                "target_facility_id": str(target.id) if target else None,
                "source_name": source.display_name if source else None,
                "target_name": target.display_name if target else None,
            }
        )

    for candidate_id, source_id, target_id in rows:
        stats["candidates_scanned"] += 1
        source = facilities.get(source_id) if source_id is not None else None
        target = facilities.get(target_id) if target_id is not None else None
        reason: str | None = None
        mergeable = False

        if source is None or target is None:
            reason = "stale: a linked facility no longer exists"
        elif source.record_status == "merged" or target.record_status == "merged":
            reason = "stale: a linked facility was already merged"
        elif source.publication_status != "public" or target.publication_status != "public":
            # Publication is a separate gate. Leave the pair pending rather than
            # terminally rejecting evidence that may become public later.
            stats["skipped_not_public"] += 1
            add_example(
                candidate_id,
                "skip",
                "a linked facility is not public",
                source,
                target,
            )
            continue
        else:
            left = refs.get(source.id)
            right = refs.get(target.id)
            if left is None or right is None:
                reason = "stale: a facility has no source link or current location"
            else:
                pair = _evaluate_pair(left, right, admin, allow_type_mismatch=True)
                if pair is None:
                    reason = "current name, type, or subtype evidence no longer matches"
                elif pair.cross_type:
                    reason = "review-only: facility types differ"
                elif not _auto_pair(pair):
                    reason = _pending_rejection_reason(pair)
                elif not _strong_pair(pair):
                    reason = (
                        "same-city name agreement only; no strong location or identifier bridge"
                    )
                elif _choose_target([left, right]).id != target.id:
                    reason = "candidate target is not the preferred survivor"
                else:
                    mergeable = True

        if mergeable:
            if dry_run:
                stats["would_merge"] += 1
                add_example(candidate_id, "merge", None, source, target)
                continue
            accept_match_candidate(
                session,
                candidate_id,
                reviewer=reviewer,
                note=(
                    "Re-evaluated current name, location and identifier evidence; "
                    "the pair still qualifies for automatic consolidation."
                ),
            )
            merge_match_candidate(
                session,
                candidate_id,
                reviewer=reviewer,
                note=("Resolved pending candidate with the current automatic consolidation rule."),
            )
            stats["merged"] += 1
            add_example(candidate_id, "merge", None, source, target)
            continue

        assert reason is not None
        reasons[reason] += 1
        if dry_run:
            stats["would_reject"] += 1
        else:
            reject_match_candidate(
                session,
                candidate_id,
                reviewer=reviewer,
                note=reason,
            )
            stats["rejected"] += 1
        add_example(candidate_id, "reject", reason, source, target)

    stats["by_reason"] = dict(reasons.most_common())
    return stats
