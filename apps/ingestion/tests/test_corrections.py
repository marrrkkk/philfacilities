"""Maintainer review and application of submitted correction suggestions."""

# mypy: disable-error-code=arg-type
# The fake session is deliberately not a SQLAlchemy Session; no DB is needed.

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import philfacilities_ingest.domain.corrections as corrections
import pytest
from philfacilities_core.db.models import AttributeAssertion, Facility, FacilityChangeEvent
from philfacilities_core.domain.corrections import CORRECTABLE_ATTRIBUTES
from philfacilities_ingest.domain.corrections import (
    CorrectionError,
    accept_correction,
    apply_correction,
    reject_correction,
)

EVIDENCE_URL = "https://example.gov.ph/official/facility-record"
REVIEWER = "Ana Maintainer"


class FakeSession:
    """Minimal session double: no database is needed for these review rules."""

    def __init__(self, facility: Any | None = None) -> None:
        self.facility = facility
        self.added: list[Any] = []
        self.flushes = 0
        self.deleted: list[Any] = []

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        self.added.append(obj)

    def delete(self, obj: Any) -> None:
        self.deleted.append(obj)

    def flush(self) -> None:
        self.flushes += 1

    def get(self, model: Any, key: Any) -> Any | None:
        if model is Facility:
            return self.facility
        return None


def _facility() -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        slug="test-school",
        display_name="Test School",
        facility_type="school",
        facility_subtype="OTHER_SCHOOL",
        facility_kind="facility",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="private",
        ownership_type="PRIVATE_UNSPECIFIED",
        operator_type="PRIVATE_UNSPECIFIED",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=False,
        updated_at=None,
    )


def _suggestion(facility: SimpleNamespace, **overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "facility_id": facility.id,
        "attribute_name": "ownership",
        "observed_value": "private",
        "proposed_value": "government",
        "reason": "The official registry lists this as government-owned.",
        "evidence_url": EVIDENCE_URL,
        "dedupe_key": "test-dedupe-key",
        "status": "accepted",
        "reviewer": REVIEWER,
        "reviewed_at": datetime.now(UTC),
        "review_note": "Verified against the official record.",
        "resolution": None,
        "change_event_id": None,
        "created_at": datetime.now(UTC),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _stub_lookups(
    monkeypatch: pytest.MonkeyPatch,
    suggestion: SimpleNamespace,
    facility: SimpleNamespace,
    source_record_id: uuid.UUID,
) -> None:
    monkeypatch.setattr(corrections, "_get_suggestion", lambda *a, **k: suggestion)
    monkeypatch.setattr(
        corrections,
        "_official_source_record",
        lambda *a, **k: SimpleNamespace(id=source_record_id),
    )


def test_accept_requires_official_evidence_url() -> None:
    session = FakeSession()
    with pytest.raises(CorrectionError, match="evidence URL"):
        accept_correction(session, uuid.uuid4(), reviewer=REVIEWER, evidence_url=None)
    with pytest.raises(CorrectionError, match="absolute http"):
        accept_correction(session, uuid.uuid4(), reviewer=REVIEWER, evidence_url="not-a-url")
    with pytest.raises(CorrectionError, match="absolute http"):
        accept_correction(session, uuid.uuid4(), reviewer=REVIEWER, evidence_url="ftp://host/doc")


def test_review_requires_a_reviewer() -> None:
    session = FakeSession()
    with pytest.raises(CorrectionError, match="reviewer is required"):
        accept_correction(session, uuid.uuid4(), reviewer="  ", evidence_url=EVIDENCE_URL)
    with pytest.raises(CorrectionError, match="reviewer is required"):
        reject_correction(session, uuid.uuid4(), reviewer="")
    with pytest.raises(CorrectionError, match="reviewer is required"):
        apply_correction(session, uuid.uuid4(), reviewer=" ")


def test_accept_and_reject_record_private_review_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    facility = _facility()
    pending = _suggestion(facility, status="pending", evidence_url=None, reviewer=None)
    monkeypatch.setattr(corrections, "_get_suggestion", lambda *a, **k: pending)
    session = FakeSession(facility)

    accepted = accept_correction(
        session,
        pending.id,
        reviewer="  Ana Maintainer  ",
        evidence_url=f"  {EVIDENCE_URL} ",
        note="Checked",
    )
    assert accepted.status == "accepted"
    assert accepted.evidence_url == EVIDENCE_URL
    assert accepted.reviewer == REVIEWER
    assert accepted.review_note == "Checked"
    assert accepted.reviewed_at is not None

    pending.status = "pending"
    rejected = reject_correction(session, pending.id, reviewer=REVIEWER, note="Evidence unrelated")
    assert rejected.status == "rejected"
    assert rejected.reviewer == REVIEWER
    assert rejected.review_note == "Evidence unrelated"


def test_status_transitions_are_guarded(monkeypatch: pytest.MonkeyPatch) -> None:
    facility = _facility()
    suggestion = _suggestion(facility)
    monkeypatch.setattr(corrections, "_get_suggestion", lambda *a, **k: suggestion)
    session = FakeSession(facility)

    with pytest.raises(CorrectionError, match="only pending"):
        accept_correction(session, suggestion.id, reviewer=REVIEWER, evidence_url=EVIDENCE_URL)
    with pytest.raises(CorrectionError, match="only pending"):
        reject_correction(session, suggestion.id, reviewer=REVIEWER)

    suggestion.status = "pending"
    with pytest.raises(CorrectionError, match="only accepted"):
        apply_correction(session, suggestion.id, reviewer=REVIEWER)

    suggestion.status = "applied"
    with pytest.raises(CorrectionError, match="only accepted"):
        apply_correction(session, suggestion.id, reviewer=REVIEWER)


def test_apply_rejects_attributes_outside_the_canonical_allowlist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    facility = _facility()
    attributes = (
        "display_name",
        "latitude",
        "inclusion_class",
        "public_access_class",
        "publication_status",
        "is_open",
    )
    for attribute in attributes:
        suggestion = _suggestion(facility, attribute_name=attribute)
        monkeypatch.setattr(corrections, "_get_suggestion", lambda *a, _s=suggestion, **k: _s)
        session = FakeSession(facility)
        with pytest.raises(CorrectionError, match="not correctable"):
            apply_correction(session, suggestion.id, reviewer=REVIEWER)
        assert session.added == []
        assert facility.ownership == "private"

    assert (
        frozenset(
            {
                "facility_subtype",
                "ownership",
                "ownership_type",
                "operator_type",
                "record_status",
            }
        )
        == CORRECTABLE_ATTRIBUTES
    )


def test_apply_requires_evidence_and_a_valid_value(monkeypatch: pytest.MonkeyPatch) -> None:
    facility = _facility()
    monkeypatch.setattr(
        corrections,
        "_official_source_record",
        lambda *a, **k: SimpleNamespace(id=uuid.uuid4()),
    )

    no_evidence = _suggestion(facility, evidence_url=None)
    monkeypatch.setattr(corrections, "_get_suggestion", lambda *a, **k: no_evidence)
    with pytest.raises(CorrectionError, match="evidence URL"):
        apply_correction(FakeSession(facility), no_evidence.id, reviewer=REVIEWER)

    bad_value = _suggestion(facility, proposed_value="not-a-vocabulary-value")
    monkeypatch.setattr(corrections, "_get_suggestion", lambda *a, **k: bad_value)
    with pytest.raises(CorrectionError, match="not a valid ownership value"):
        apply_correction(FakeSession(facility), bad_value.id, reviewer=REVIEWER)


def test_apply_requires_a_real_source_record(monkeypatch: pytest.MonkeyPatch) -> None:
    facility = _facility()
    suggestion = _suggestion(facility)
    monkeypatch.setattr(corrections, "_get_suggestion", lambda *a, **k: suggestion)
    monkeypatch.setattr(corrections, "_official_source_record", lambda *a, **k: None)
    with pytest.raises(CorrectionError, match="No non-synthetic source record"):
        apply_correction(FakeSession(facility), suggestion.id, reviewer=REVIEWER)


def test_apply_dry_run_writes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    facility = _facility()
    source_record_id = uuid.uuid4()
    suggestion = _suggestion(facility)
    _stub_lookups(monkeypatch, suggestion, facility, source_record_id)
    session = FakeSession(facility)

    result = apply_correction(session, suggestion.id, reviewer=REVIEWER, dry_run=True)

    assert result["would_apply"] is True
    assert result["dry_run"] is True
    assert result["new_value"] == "government"
    assert result["old_value"] == "private"
    assert result["evidence_url"] == EVIDENCE_URL
    assert result["source_record_id"] == str(source_record_id)
    assert session.added == []
    assert session.flushes == 0
    assert facility.ownership == "private"
    assert suggestion.status == "accepted"


def test_apply_writes_source_backed_assertion_and_nonpersonal_change_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    facility = _facility()
    source_record_id = uuid.uuid4()
    suggestion = _suggestion(facility)
    _stub_lookups(monkeypatch, suggestion, facility, source_record_id)
    original_assertion = AttributeAssertion(
        facility_id=facility.id,
        attribute_name="ownership",
        source_record_id=source_record_id,
        raw_value="private",
        normalized_value="private",
    )
    before = {
        name: getattr(facility, name)
        for name in (
            "facility_subtype",
            "ownership",
            "ownership_type",
            "operator_type",
            "record_status",
            "publication_status",
            "inclusion_class",
            "display_name",
        )
    }
    session = FakeSession(facility)

    result = apply_correction(session, suggestion.id, reviewer=REVIEWER, dry_run=False)

    assertion, event = session.added
    assert isinstance(assertion, AttributeAssertion)
    assert isinstance(event, FacilityChangeEvent)
    assert assertion.facility_id == facility.id
    assert assertion.attribute_name == "ownership"
    assert assertion.source_record_id == source_record_id
    assert assertion.raw_value == "government"
    assert assertion.normalized_value == "government"
    assert assertion.review_status == "confirmed"
    assert EVIDENCE_URL in assertion.source_field

    assert event.facility_id == facility.id
    assert event.change_type == "correction"
    assert event.attribute_name == "ownership"
    assert event.old_value == {"value": "private"}
    assert event.new_value == {
        "value": "government",
        "source_value": "government",
        "evidence_url": EVIDENCE_URL,
    }
    assert event.source_record_id == source_record_id
    assert event.changed_by == f"correction-review:{suggestion.id}"
    assert REVIEWER not in event.changed_by

    assert facility.ownership == "government"
    after = {name: getattr(facility, name) for name in before}
    assert after == {**before, "ownership": "government"}

    assert suggestion.status == "applied"
    assert suggestion.change_event_id == event.id
    assert suggestion.resolution["change_event_id"] == str(event.id)
    assert suggestion.resolution["evidence_url"] == EVIDENCE_URL
    assert suggestion.reviewer == REVIEWER
    assert result["applied"] is True
    assert result["change_event_id"] == str(event.id)

    # Existing source claims are never overwritten or deleted.
    assert original_assertion.raw_value == "private"
    assert original_assertion not in session.added
    assert session.deleted == []


def test_apply_command_is_dry_run_unless_apply_is_passed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import philfacilities_ingest.domain.fusion as fusion
    from philfacilities_ingest.cli import corrections_app
    from philfacilities_ingest.commands import corrections as commands
    from typer.testing import CliRunner

    facility_id = uuid.uuid4()
    payload = {
        "suggestion_id": str(uuid.uuid4()),
        "facility_id": str(facility_id),
        "attribute": "ownership",
        "old_value": "private",
        "new_value": "government",
        "evidence_url": EVIDENCE_URL,
        "source_record_id": str(uuid.uuid4()),
        "dry_run": True,
        "would_apply": True,
    }
    fusion_mock = MagicMock()
    monkeypatch.setattr(commands, "apply_correction", lambda *a, **k: dict(payload))
    monkeypatch.setattr(commands, "_session", lambda: (MagicMock(), MagicMock()))
    monkeypatch.setattr(fusion, "build_attribute_fusions", fusion_mock)
    runner = CliRunner()
    suggestion_id = str(uuid.uuid4())

    dry = runner.invoke(
        corrections_app,
        ["apply", suggestion_id, "--reviewer", REVIEWER],
    )
    assert dry.exit_code == 0
    assert '"would_apply": true' in dry.output
    fusion_mock.assert_not_called()

    written = runner.invoke(
        corrections_app,
        ["apply", suggestion_id, "--reviewer", REVIEWER, "--apply"],
    )
    assert written.exit_code == 0
    fusion_mock.assert_called_once()
    assert fusion_mock.call_args.kwargs["facility_ids"] == {facility_id}
