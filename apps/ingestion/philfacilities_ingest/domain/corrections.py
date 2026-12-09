"""Maintainer review and source-backed application of correction suggestions.

A submitted correction is an unverified tip, never authoritative evidence. Accepting
one records the maintainer's official evidence URL; applying it adds a new
human-confirmed attribute assertion and an append-only change event. No source
record, raw release or original assertion is rewritten, and the change event's
``changed_by`` is a non-personal label because change events are public.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from philfacilities_core.db.models import (
    AttributeAssertion,
    CorrectionSuggestion,
    Dataset,
    Facility,
    FacilityChangeEvent,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_core.domain.corrections import CORRECTABLE_ATTRIBUTES
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.fusion import (
    _canonical_value,
)

PENDING = "pending"
ACCEPTED = "accepted"
REJECTED = "rejected"
APPLIED = "applied"

CORRECTION_CHANGE_TYPE = "correction"
CONFIRMED_ASSERTION_STATUS = "confirmed"
# AttributeAssertion has no URL column; the evidence URL is recorded on the new
# claim's source field, and in full on the change event and the suggestion row.
EVIDENCE_SOURCE_FIELD = "correction_evidence_url"


class CorrectionError(Exception):
    """Raised when a review action cannot be applied safely."""


def _validate_evidence_url(evidence_url: str | None) -> str:
    if not evidence_url or not evidence_url.strip():
        raise CorrectionError("An official evidence URL is required to review a correction.")
    url = evidence_url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise CorrectionError("The evidence URL must be an absolute http(s) URL.")
    return url


def _get_suggestion(
    session: Session, suggestion_id: uuid.UUID, *, lock: bool = False
) -> CorrectionSuggestion:
    query = select(CorrectionSuggestion).where(CorrectionSuggestion.id == suggestion_id)
    if lock:
        query = query.with_for_update()
    suggestion = session.scalars(query).first()
    if suggestion is None:
        raise CorrectionError(f"No correction suggestion exists with id {suggestion_id}.")
    return suggestion


def list_corrections(
    session: Session, *, status: str | None = PENDING, limit: int = 50
) -> list[CorrectionSuggestion]:
    """Return suggestions newest first, optionally filtered by review status."""
    query = (
        select(CorrectionSuggestion).order_by(CorrectionSuggestion.created_at.desc()).limit(limit)
    )
    if status and status != "all":
        query = query.where(CorrectionSuggestion.status == status)
    return list(session.scalars(query).all())


def correction_status_counts(session: Session) -> dict[str, int]:
    counts: dict[str, int] = dict(
        session.execute(
            select(CorrectionSuggestion.status, func.count()).group_by(CorrectionSuggestion.status)
        ).all()
    )
    return {key: counts.get(key, 0) for key in (PENDING, ACCEPTED, REJECTED, APPLIED)}


def accept_correction(
    session: Session,
    suggestion_id: uuid.UUID,
    *,
    reviewer: str,
    evidence_url: str | None,
    note: str | None = None,
) -> CorrectionSuggestion:
    """Accept a pending suggestion after a maintainer supplies official evidence."""

    if not reviewer.strip():
        raise CorrectionError("A reviewer is required.")
    validated_url = _validate_evidence_url(evidence_url)
    suggestion = _get_suggestion(session, suggestion_id, lock=True)
    if suggestion.status != PENDING:
        raise CorrectionError(
            f"Suggestion is {suggestion.status}; only pending suggestions can be accepted."
        )
    suggestion.status = ACCEPTED
    suggestion.evidence_url = validated_url
    suggestion.reviewer = reviewer.strip()
    suggestion.reviewed_at = datetime.now(UTC)
    suggestion.review_note = note
    session.flush()
    return suggestion


def reject_correction(
    session: Session,
    suggestion_id: uuid.UUID,
    *,
    reviewer: str,
    note: str | None = None,
) -> CorrectionSuggestion:
    """Reject a pending suggestion and retain it as review history."""

    if not reviewer.strip():
        raise CorrectionError("A reviewer is required.")
    suggestion = _get_suggestion(session, suggestion_id, lock=True)
    if suggestion.status != PENDING:
        raise CorrectionError(
            f"Suggestion is {suggestion.status}; only pending suggestions can be rejected."
        )
    suggestion.status = REJECTED
    suggestion.reviewer = reviewer.strip()
    suggestion.reviewed_at = datetime.now(UTC)
    suggestion.review_note = note
    session.flush()
    return suggestion


def _official_source_record(session: Session, facility_id: uuid.UUID) -> SourceRecord | None:
    """Pick a real, non-synthetic source record already linked to the facility.

    The evidence URL is the source of the corrected value. An existing source
    record is only the provenance anchor required by ``AttributeAssertion``: a
    new record, dataset or agency would fabricate an official release.
    """

    rows = session.execute(
        select(SourceRecord, Dataset, Release)
        .join(FacilitySourceLink, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, Release.id == SourceRecord.release_id)
        .join(Dataset, Dataset.id == Release.dataset_id)
        .where(FacilitySourceLink.facility_id == facility_id)
    ).all()
    candidates = [
        (record, dataset, release) for record, dataset, release in rows if not dataset.is_synthetic
    ]
    candidates.sort(
        key=lambda item: (
            (item[1].authority_level or "").casefold() != "official",
            -(item[2].retrieved_at.timestamp() if item[2].retrieved_at else 0),
            str(item[0].id),
        )
    )
    return candidates[0][0] if candidates else None


def apply_correction(
    session: Session,
    suggestion_id: uuid.UUID,
    *,
    reviewer: str,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Apply one accepted, evidence-backed correction to a canonical facility.

    Only the six allowlisted classification fields may change. The original
    source claims stay untouched: the correction is a new, review-confirmed
    assertion alongside them, with a public change event that never names the
    reviewer. A dry run performs no writes.
    """

    if not reviewer.strip():
        raise CorrectionError("A reviewer is required.")
    suggestion = _get_suggestion(session, suggestion_id, lock=True)
    if suggestion.status != ACCEPTED:
        raise CorrectionError(
            f"Suggestion is {suggestion.status}; only accepted suggestions can be applied. "
            "Review it first."
        )
    attribute = suggestion.attribute_name
    if attribute not in CORRECTABLE_ATTRIBUTES:
        raise CorrectionError(
            f"Attribute {attribute!r} is not correctable; allowed attributes are "
            + ", ".join(sorted(CORRECTABLE_ATTRIBUTES))
            + "."
        )
    evidence_url = _validate_evidence_url(suggestion.evidence_url)
    canonical = _canonical_value(attribute, suggestion.proposed_value)
    if canonical is None:
        raise CorrectionError(
            f"Proposed value {suggestion.proposed_value!r} is not a valid {attribute} value."
        )
    facility = session.get(Facility, suggestion.facility_id)
    if facility is None:
        raise CorrectionError("The suggestion's facility no longer exists.")
    source_record = _official_source_record(session, facility.id)
    if source_record is None:
        raise CorrectionError(
            "No non-synthetic source record is linked to this facility; refusing to apply "
            "an unsourced correction."
        )

    # The reporter's claim about the old value is never trusted; the server-side
    # snapshot stored with the suggestion is the audit baseline.
    old_value = suggestion.observed_value
    result: dict[str, Any] = {
        "suggestion_id": str(suggestion.id),
        "facility_id": str(facility.id),
        "attribute": attribute,
        "old_value": old_value,
        "new_value": canonical,
        "proposed_value": suggestion.proposed_value,
        "evidence_url": evidence_url,
        "source_record_id": str(source_record.id),
        "dry_run": dry_run,
    }
    if dry_run:
        result["would_apply"] = True
        return result

    now = datetime.now(UTC)
    assertion = AttributeAssertion(
        facility_id=facility.id,
        attribute_name=attribute,
        source_record_id=source_record.id,
        source_field=f"{EVIDENCE_SOURCE_FIELD}:{evidence_url}"[:160],
        raw_value=suggestion.proposed_value,
        normalized_value=canonical,
        review_status=CONFIRMED_ASSERTION_STATUS,
    )
    session.add(assertion)
    session.flush()

    setattr(facility, attribute, canonical)
    facility.updated_at = now

    event = FacilityChangeEvent(
        facility_id=facility.id,
        change_type=CORRECTION_CHANGE_TYPE,
        attribute_name=attribute,
        old_value={"value": old_value},
        new_value={
            "value": canonical,
            "source_value": suggestion.proposed_value,
            "evidence_url": evidence_url,
        },
        source_record_id=source_record.id,
        changed_by=f"correction-review:{suggestion.id}",
    )
    session.add(event)
    session.flush()

    suggestion.status = APPLIED
    suggestion.change_event_id = event.id
    suggestion.resolution = {
        "applied_at": now.isoformat(),
        "applied_by": reviewer.strip(),
        "attribute": attribute,
        "old_value": old_value,
        "new_value": canonical,
        "evidence_url": evidence_url,
        "source_record_id": str(source_record.id),
        "assertion_id": str(assertion.id),
        "change_event_id": str(event.id),
    }
    session.flush()
    result.update(
        applied=True,
        assertion_id=str(assertion.id),
        change_event_id=str(event.id),
    )
    return result
