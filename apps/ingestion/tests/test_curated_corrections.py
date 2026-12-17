"""Curated correction validation, application, and replay behaviour."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from philfacilities_core.db.models import (
    Agency,
    AttributeAssertion,
    Dataset,
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    FacilitySlugAlias,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_ingest.domain.curated import (
    CONFLICT,
    DUPLICATE_ID,
    EVIDENCE_MISSING,
    OBSERVED_MISMATCH,
    REF_AMBIGUOUS,
    REF_NOT_FOUND,
    VOCABULARY_INVALID,
    CuratedError,
    apply_curated,
    load_corrections,
    plan_corrections,
    validate_curated,
)
from sqlalchemy import func, select

pytestmark = pytest.mark.integration

EVIDENCE = [
    {
        "url": "https://example.gov.ph/official-record",
        "retrieved_at": "2026-12-03",
        "quote": "The official record states the reviewed value.",
    }
]


def _suffix() -> str:
    return uuid.uuid4().hex[:10]


def _facility_with_source(
    session,
    *,
    ownership: str = "private",
    display_name: str | None = None,
    slug: str | None = None,
) -> tuple[Facility, dict[str, str]]:
    suffix = _suffix()
    agency = Agency(
        name=f"Curated test agency {suffix}",
        short_code=f"ct-{suffix}",
        publisher_type="government",
    )
    session.add(agency)
    session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug=f"curated-test-{suffix}",
        name="Curated test source",
        publication_status="published",
        redistribution_status="publicly_available_verified",
        authority_level="official",
    )
    session.add(dataset)
    session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label=f"CURATED-TEST-{suffix}",
        retrieved_at=datetime.now(UTC),
        sha256=uuid.uuid4().hex * 2,
        ingestion_status="published",
        publication_status="published",
    )
    session.add(release)
    session.flush()
    record = SourceRecord(
        release_id=release.id,
        source_record_key=f"record-{suffix}",
        raw_payload={"name": display_name or f"Curated Test Facility {suffix}"},
        raw_record_hash=uuid.uuid4().hex * 2,
    )
    session.add(record)
    session.flush()
    facility = Facility(
        slug=slug or f"curated-test-facility-{suffix}",
        display_name=display_name or f"Curated Test Facility {suffix}",
        facility_type="school",
        facility_subtype="HIGHER_EDUCATION_INSTITUTION",
        facility_kind="facility",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership=ownership,
        ownership_type="PRIVATE_UNSPECIFIED",
        operator_type="PRIVATE_UNSPECIFIED",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=False,
    )
    session.add(facility)
    session.flush()
    entity_id = f"entity-{suffix}"
    session.add(
        FacilitySourceLink(
            facility_id=facility.id,
            source_record_id=record.id,
            source_entity_id=entity_id,
            match_method="exact",
            match_status="accepted",
        )
    )
    session.flush()
    return facility, {
        "agency_code": agency.short_code,
        "source_entity_id": entity_id,
    }


def _record(target: dict[str, str], **overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "schema_version": 1,
        "correction_id": f"corr-{uuid.uuid4().hex[:10]}",
        "target": target,
        "attribute": "ownership",
        "observed_value": "private",
        "proposed_value": "government",
        "reason": "The official record identifies the reviewed value.",
        "evidence": EVIDENCE,
        "reviewer": "role:data-maintainer",
        "reviewed_at": "2026-12-03",
    }
    values.update(overrides)
    return values


def _write(tmp_path: Path, *records: dict[str, Any], name: str = "test.jsonl") -> Path:
    directory = tmp_path / "corrections"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(
        "\n".join(json.dumps(record, sort_keys=True) for record in records) + "\n",
        encoding="utf-8",
    )
    return path


def test_schema_rejects_missing_evidence(tmp_path: Path) -> None:
    target = {"agency_code": "osm", "source_entity_id": "osm:way/1"}
    record = _record(target)
    record.pop("evidence")
    path = _write(tmp_path, record)
    with pytest.raises(CuratedError) as exc:
        load_corrections(path)
    assert exc.value.code == EVIDENCE_MISSING


def test_schema_rejects_unknown_attribute(tmp_path: Path) -> None:
    target = {"agency_code": "osm", "source_entity_id": "osm:way/1"}
    path = _write(tmp_path, _record(target, attribute="color"))
    with pytest.raises(CuratedError) as exc:
        load_corrections(path)
    assert exc.value.code == VOCABULARY_INVALID


def test_duplicate_id_fails(db_session, tmp_path: Path) -> None:
    _facility, target = _facility_with_source(db_session)
    record = _record(target, correction_id="corr-duplicate")
    path = _write(tmp_path, record, dict(record))
    try:
        records = load_corrections(path)
        with pytest.raises(CuratedError) as exc:
            plan_corrections(db_session, records)
        assert exc.value.code == DUPLICATE_ID
    finally:
        db_session.rollback()


def test_conflict_fails_before_write(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session)
    first = _record(target, proposed_value="government")
    second = _record(target, proposed_value="private", observed_value="unknown")
    path = _write(tmp_path, first, second)
    try:
        with pytest.raises(CuratedError) as exc:
            apply_curated(db_session, path, apply=True)
        assert exc.value.code == CONFLICT
        db_session.refresh(facility)
        assert facility.ownership == "private"
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(AttributeAssertion)
                .where(AttributeAssertion.facility_id == facility.id)
            )
            == 0
        )
    finally:
        db_session.rollback()


def test_observed_mismatch_fails(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session, ownership="unknown")
    record = _record(target, observed_value="private", proposed_value="government")
    path = _write(tmp_path, record)
    try:
        with pytest.raises(CuratedError) as exc:
            apply_curated(db_session, path, apply=True)
        assert exc.value.code == OBSERVED_MISMATCH
        db_session.refresh(facility)
        assert facility.ownership == "unknown"
    finally:
        db_session.rollback()


def test_missing_subtype_accepts_blank_observed(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session)
    facility.facility_subtype = None
    db_session.flush()
    record = _record(
        target,
        attribute="facility_subtype",
        observed_value="",
        proposed_value="OTHER_SCHOOL",
    )
    path = _write(tmp_path, record)
    try:
        result = apply_curated(db_session, path, apply=True)
        db_session.refresh(facility)
        assert result["applied"] == 1
        assert facility.facility_subtype == "OTHER_SCHOOL"
    finally:
        db_session.rollback()


def test_attribute_writes_assertion_and_event(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session)
    record = _record(target)
    path = _write(tmp_path, record)
    try:
        result = apply_curated(db_session, path, apply=True)
        assert result["applied"] == 1
        db_session.refresh(facility)
        assert facility.ownership == "government"
        assertion = db_session.scalars(
            select(AttributeAssertion).where(
                AttributeAssertion.facility_id == facility.id,
                AttributeAssertion.attribute_name == "ownership",
            )
        ).one()
        assert assertion.review_status == "confirmed"
        assert assertion.source_field == "curated:ownership"
        assert assertion.transformation_version == "curated-v1"
        event = db_session.scalars(
            select(FacilityChangeEvent).where(FacilityChangeEvent.facility_id == facility.id)
        ).one()
        assert event.changed_by == f"curated:{record['correction_id']}"
        assert event.new_value["value"] == "government"
        release = db_session.get(Release, result["release"]["id"])
        assert release is not None
        assert release.source_release_label == result["release"]["label"]
        assert release.publication_status == "published"
        dataset = db_session.get(Dataset, release.dataset_id)
        assert dataset is not None
        assert dataset.authority_level == "curated"
        source_record = db_session.scalars(
            select(SourceRecord).where(
                SourceRecord.release_id == release.id,
                SourceRecord.source_record_key == record["correction_id"],
            )
        ).one()
        assert source_record.raw_payload["correction_id"] == record["correction_id"]
    finally:
        db_session.rollback()


def test_attribute_idempotent(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session)
    path = _write(tmp_path, _record(target))
    try:
        first = apply_curated(db_session, path, apply=True)
        assert first["applied"] == 1
        assertion_count = db_session.scalar(
            select(func.count())
            .select_from(AttributeAssertion)
            .where(AttributeAssertion.facility_id == facility.id)
        )
        event_count = db_session.scalar(
            select(func.count())
            .select_from(FacilityChangeEvent)
            .where(FacilityChangeEvent.facility_id == facility.id)
        )
        second = apply_curated(db_session, path, apply=True)
        assert second["applied"] == 0
        assert second["noops"] == 1
        assert second["release"]["id"] == first["release"]["id"]
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(AttributeAssertion)
                .where(AttributeAssertion.facility_id == facility.id)
            )
            == assertion_count
        )
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(FacilityChangeEvent)
                .where(FacilityChangeEvent.facility_id == facility.id)
            )
            == event_count
        )
    finally:
        db_session.rollback()


def test_name_keeps_slug_and_adds_alias(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(
        db_session, display_name="Old Curated Name", slug=f"old-curated-name-{_suffix()}"
    )
    old_slug = facility.slug
    record = _record(
        target,
        attribute="display_name",
        observed_value="Old Curated Name",
        proposed_value="New Curated Name",
    )
    path = _write(tmp_path, record)
    try:
        apply_curated(db_session, path, apply=True)
        db_session.refresh(facility)
        assert facility.display_name == "New Curated Name"
        assert facility.slug == old_slug
        alias = db_session.scalars(
            select(FacilitySlugAlias).where(FacilitySlugAlias.slug == old_slug)
        ).one()
        assert alias.facility_id == facility.id
        event = db_session.scalars(
            select(FacilityChangeEvent).where(
                FacilityChangeEvent.facility_id == facility.id,
                FacilityChangeEvent.attribute_name == "display_name",
            )
        ).one()
        assert event.old_value["value"] == "Old Curated Name"
        assert event.new_value["value"] == "New Curated Name"
    finally:
        db_session.rollback()


def test_location_demotes_old_current(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session)
    old_location = FacilityLocation(
        facility_id=facility.id,
        latitude=14.100000,
        longitude=121.100000,
        precision="map_geocoded",
        method="test_point",
        psgc_code="0403411012",
        review_status="source_supplied",
        is_current=True,
    )
    db_session.add(old_location)
    db_session.flush()
    record = _record(
        target,
        attribute="location",
        observed_value={"psgc_code": "0403411012"},
        proposed_value={
            "psgc_code": "0403411004",
            "latitude": 14.160310,
            "longitude": 121.237609,
            "precision": "map_geocoded",
            "method": "curated_psgc",
        },
    )
    path = _write(tmp_path, record)
    try:
        apply_curated(db_session, path, apply=True)
        # Reapplying a location correction is a noop, not an observed mismatch.
        assert apply_curated(db_session, path, apply=True)["noops"] == 1
        db_session.refresh(old_location)
        assert old_location.is_current is False
        assert old_location.valid_to is not None
        current = db_session.scalars(
            select(FacilityLocation).where(
                FacilityLocation.facility_id == facility.id,
                FacilityLocation.is_current.is_(True),
            )
        ).one()
        assert current.id != old_location.id
        assert current.psgc_code == "0403411004"
        assert current.review_status == "confirmed"
        assert current.source_record_id is not None
        event = db_session.scalars(
            select(FacilityChangeEvent).where(
                FacilityChangeEvent.facility_id == facility.id,
                FacilityChangeEvent.attribute_name == "location",
            )
        ).one()
        assert event.old_value["location_id"] == str(old_location.id)
        assert event.new_value["location_id"] == str(current.id)
    finally:
        db_session.rollback()


def test_two_location_corrections_compose(db_session, tmp_path: Path) -> None:
    """Sequential location corrections for one facility compose onto the
    current row the previous correction created, instead of colliding with
    the plan-time current row (unique-violation on the current index)."""
    facility, target = _facility_with_source(db_session)
    old_location = FacilityLocation(
        facility_id=facility.id,
        latitude=14.100000,
        longitude=121.100000,
        precision="map_geocoded",
        method="test_point",
        psgc_code="0403411012",
        review_status="source_supplied",
        is_current=True,
    )
    db_session.add(old_location)
    db_session.flush()
    # Second source link to the same facility: the planner's conflict key is
    # the target entity, so corrections via different links both plan, then
    # apply sequentially onto one facility.
    suffix2 = _suffix()
    agency2 = Agency(
        name=f"Curated test agency two {suffix2}",
        short_code=f"ct2-{suffix2}",
        publisher_type="government",
    )
    db_session.add(agency2)
    db_session.flush()
    dataset2 = Dataset(
        agency_id=agency2.id,
        slug=f"curated-test-two-{suffix2}",
        name="Curated test source two",
        publication_status="published",
        redistribution_status="publicly_available_verified",
        authority_level="official",
    )
    db_session.add(dataset2)
    db_session.flush()
    release2 = Release(
        dataset_id=dataset2.id,
        source_release_label=f"CURATED-TEST-TWO-{suffix2}",
        retrieved_at=datetime.now(UTC),
        sha256=uuid.uuid4().hex * 2,
        ingestion_status="published",
        publication_status="published",
    )
    db_session.add(release2)
    db_session.flush()
    record2 = SourceRecord(
        release_id=release2.id,
        source_record_key=f"record2-{suffix2}",
        raw_payload={"name": "Curated Test Facility Two"},
        raw_record_hash=uuid.uuid4().hex * 2,
    )
    db_session.add(record2)
    db_session.flush()
    entity2 = f"entity2-{suffix2}"
    db_session.add(
        FacilitySourceLink(
            facility_id=facility.id,
            source_record_id=record2.id,
            source_entity_id=entity2,
            match_method="exact",
            match_status="accepted",
        )
    )
    db_session.flush()
    target2 = {"agency_code": agency2.short_code, "source_entity_id": entity2}
    postal = _record(
        target,
        attribute="location",
        observed_value={"postal_code": None},
        proposed_value={"postal_code": "4301"},
    )
    psgc = _record(
        target2,
        attribute="location",
        observed_value={"psgc_code": "0403411012"},
        proposed_value={"psgc_code": "0403411004"},
    )
    path = _write(tmp_path, postal, psgc)
    try:
        apply_curated(db_session, path, apply=True)
        currents = db_session.scalars(
            select(FacilityLocation).where(
                FacilityLocation.facility_id == facility.id,
                FacilityLocation.is_current.is_(True),
            )
        ).all()
        assert len(currents) == 1
        assert currents[0].postal_code == "4301"
        assert currents[0].psgc_code == "0403411004"
    finally:
        db_session.rollback()


def test_correction_survives_replay(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session)
    path = _write(tmp_path, _record(target))
    try:
        first = apply_curated(db_session, path, apply=True)
        assert facility.ownership == "government"
        # Simulate a source replay that restores the source's original value.
        facility.ownership = "private"
        db_session.flush()
        second = apply_curated(db_session, path, apply=True)
        db_session.refresh(facility)
        assert facility.ownership == "government"
        assert second["release"]["id"] == first["release"]["id"]
    finally:
        db_session.rollback()


def test_release_reused_on_identical_content(db_session, tmp_path: Path) -> None:
    _facility, target = _facility_with_source(db_session)
    path = _write(tmp_path, _record(target))
    try:
        first = apply_curated(db_session, path, apply=True)
        dataset_id = first["release"]["dataset_id"]
        release_count = db_session.scalar(
            select(func.count())
            .select_from(Release)
            .where(Release.dataset_id == uuid.UUID(dataset_id))
        )
        second = apply_curated(db_session, path, apply=True)
        assert second["release"]["id"] == first["release"]["id"]
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(Release)
                .where(Release.dataset_id == uuid.UUID(dataset_id))
            )
            == release_count
        )
    finally:
        db_session.rollback()


def test_superseding_record_is_the_active_decision(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session)
    first = _record(target, correction_id="corr-supersede-first")
    first_path = _write(tmp_path, first, name="first.jsonl")
    try:
        apply_curated(db_session, first_path, apply=True)
        assert facility.ownership == "government"
        second = _record(
            target,
            correction_id="corr-supersede-second",
            observed_value="government",
            proposed_value="private",
            supersedes="corr-supersede-first",
        )
        second_path = _write(tmp_path, second, name="second.jsonl")
        assert second_path.exists()
        result = apply_curated(db_session, tmp_path, apply=True)
        db_session.refresh(facility)
        assert facility.ownership == "private"
        assert result["records"] == 2
        assert result["active"] == 1
        assert result["superseded"] == 1
    finally:
        db_session.rollback()


def test_ambiguous_ref_fails(db_session, tmp_path: Path) -> None:
    facility, target = _facility_with_source(db_session)
    # Attach the same exact ref to a second facility.
    second = Facility(
        slug=f"curated-ambiguous-{_suffix()}",
        display_name="Second Facility",
        facility_type="school",
        facility_subtype="HIGHER_EDUCATION_INSTITUTION",
        facility_kind="facility",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="private",
        ownership_type="PRIVATE_UNSPECIFIED",
        operator_type="PRIVATE_UNSPECIFIED",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=False,
    )
    db_session.add(second)
    db_session.flush()
    record = db_session.scalars(
        select(SourceRecord)
        .join(FacilitySourceLink, FacilitySourceLink.source_record_id == SourceRecord.id)
        .where(FacilitySourceLink.facility_id == facility.id)
    ).one()
    db_session.add(
        FacilitySourceLink(
            facility_id=second.id,
            source_record_id=record.id,
            source_entity_id=target["source_entity_id"],
            match_method="exact",
            match_status="accepted",
        )
    )
    db_session.flush()
    path = _write(tmp_path, _record(target))
    try:
        with pytest.raises(CuratedError) as exc:
            plan_corrections(db_session, load_corrections(path))
        assert exc.value.code == REF_AMBIGUOUS
    finally:
        db_session.rollback()


def test_ref_not_found_fails(db_session, tmp_path: Path) -> None:
    target = {"agency_code": "osm", "source_entity_id": f"osm:way/{uuid.uuid4().int}"}
    path = _write(tmp_path, _record(target))
    try:
        with pytest.raises(CuratedError) as exc:
            plan_corrections(db_session, load_corrections(path))
        assert exc.value.code == REF_NOT_FOUND
    finally:
        db_session.rollback()


def test_applied_correction_links_facility_to_curated_record(db_session, tmp_path: Path) -> None:
    """Provenance P8: the assertion's facility must link to the curated record."""

    facility, target = _facility_with_source(db_session)
    path = _write(tmp_path, _record(target))
    try:
        result = apply_curated(db_session, path, apply=True)
        assert result["applied"] == 1

        assertion = db_session.scalars(
            select(AttributeAssertion).where(
                AttributeAssertion.facility_id == facility.id,
                AttributeAssertion.attribute_name == "ownership",
            )
        ).one()
        link = db_session.scalars(
            select(FacilitySourceLink).where(
                FacilitySourceLink.facility_id == facility.id,
                FacilitySourceLink.source_record_id == assertion.source_record_id,
            )
        ).one()
        assert link.match_method == "curated_correction"
        assert link.source_entity_id is None

        # Replay is a noop but must stay linked and idempotent.
        replay = apply_curated(db_session, path, apply=True)
        assert replay["applied"] == 0
        assert replay["noops"] == 1
        count = db_session.scalar(
            select(func.count(FacilitySourceLink.id)).where(
                FacilitySourceLink.facility_id == facility.id,
                FacilitySourceLink.source_record_id == assertion.source_record_id,
            )
        )
        assert count == 1
    finally:
        db_session.rollback()


def test_validate_reports_noop_for_matching_value(db_session, tmp_path: Path) -> None:
    _facility, target = _facility_with_source(db_session, ownership="government")
    path = _write(tmp_path, _record(target))
    try:
        result = validate_curated(db_session, path)
        assert result["ok"] is True
        assert result["would_apply"] == 0
        assert result["noops"] == 1
    finally:
        db_session.rollback()
