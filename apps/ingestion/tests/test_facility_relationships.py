"""Campus hierarchy relationships: PARENT_OF writes, replay, and crosswalks."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

import pytest
from philfacilities_core.db.models import (
    Dataset,
    Facility,
    FacilityRelationship,
    FacilitySourceLink,
    QualityIssue,
    Release,
    SourceRecord,
)
from philfacilities_ingest.contracts import (
    FacilityCandidate,
    FacilityRef,
    LocationData,
    ParentRef,
    ParsedRelease,
    ParsedRow,
    ReleaseSpec,
    ValidationResult,
)
from philfacilities_ingest.pipeline import run_ingestion
from sqlalchemy import func, select

from conftest import get_json

pytestmark = pytest.mark.integration


class _ScriptedAdapter:
    """Parse a fixed candidate list with no validation rejections."""

    source_code = "synthetic"

    def __init__(
        self,
        candidates: list[FacilityCandidate],
        *,
        parser_version: str = "relationship-v1",
        schema_version: str = "relationship-schema-v1",
    ) -> None:
        self.candidates = candidates
        self.parser_version = parser_version
        self.schema_version = schema_version

    def parse(self, spec: ReleaseSpec) -> ParsedRelease:
        return ParsedRelease(
            rows=[
                ParsedRow(
                    source_record_key=candidate.source_record_key,
                    row_reference=candidate.row_reference,
                    raw_payload={"name": candidate.display_name},
                    normalized_payload={"name": candidate.display_name},
                )
                for candidate in self.candidates
            ],
            parser_version=self.parser_version,
            schema_version=self.schema_version,
        )

    def validate(self, parsed: ParsedRelease) -> ValidationResult:
        return ValidationResult(
            issues=[],
            accepted_rows=len(parsed.rows),
            rejected_rows=0,
        )

    def normalize(self, parsed: ParsedRelease) -> list[FacilityCandidate]:
        return self.candidates


def _spec(*, token: str, agency_code: str, dataset_slug: str) -> ReleaseSpec:
    return ReleaseSpec(
        agency_code=agency_code,
        agency_name=f"Relationship test agency {token}",
        dataset_slug=dataset_slug,
        dataset_name=f"Relationship test dataset {token}",
        release_label=f"TEST-RELATIONSHIP-{token}-{dataset_slug}",
        filename=f"{dataset_slug}-{token}.json",
        content=f'{{"token":"{token}","dataset":"{dataset_slug}"}}'.encode(),
        source_published_at=datetime(2026, 1, 1, tzinfo=UTC),
        retrieved_at=datetime.now(UTC),
        reference_period_start=date(2026, 1, 1),
        reference_period_end=date(2026, 1, 31),
        redistribution_status="not_applicable",
        access_method="synthetic_fixture",
        license_identifier="Synthetic fixture; no source-data rights",
        is_synthetic=True,
        enqueue_cross_source_matches=False,
        notes="Test-only release; not an official dataset.",
    )


def _candidate(
    *,
    key: str,
    name: str,
    entity_id: str | None = None,
    facility_kind: str = "facility",
    enrichment_only: bool = False,
    link_only: bool = False,
    link_refs: list[FacilityRef] | None = None,
    parent: ParentRef | None = None,
) -> FacilityCandidate:
    return FacilityCandidate(
        source_record_key=f"record-{key}",
        row_reference=f"row-{key}",
        display_name=name,
        facility_type="government_office",
        facility_subtype=None,
        facility_kind=facility_kind,
        ownership="government",
        record_status="active_in_registry",
        location=LocationData(),
        source_entity_id=entity_id or f"entity-{key}",
        inclusion_class="GOVERNMENT_FACILITY",
        enrichment_only=enrichment_only,
        link_only=link_only,
        link_refs=link_refs or [],
        parent=parent,
    )


def _release_for(db_session, dataset_slug: str) -> Release:
    release = db_session.scalars(
        select(Release)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .where(Dataset.slug == dataset_slug)
        .order_by(Release.retrieved_at.desc())
    ).first()
    assert release is not None
    return release


def _facility_by_entity(db_session, release: Release, entity_id: str) -> Facility:
    facility_id = db_session.scalar(
        select(FacilitySourceLink.facility_id)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .where(
            SourceRecord.release_id == release.id,
            FacilitySourceLink.source_entity_id == entity_id,
        )
    )
    assert facility_id is not None
    facility = db_session.get(Facility, facility_id)
    assert facility is not None
    return facility


def test_parent_of_links_a_campus_unit_to_its_parent(db_session, client) -> None:
    token = uuid.uuid4().hex[:10]
    parent_agency = f"test-campus-parent-{token}"
    child_agency = f"test-campus-child-{token}"

    parent_spec = _spec(
        token=token, agency_code=parent_agency, dataset_slug=f"campus-parent-{token}"
    )
    parent_result = run_ingestion(
        spec=parent_spec,
        adapter=_ScriptedAdapter([_candidate(key="parent", name="Synthetic University")]),
        session=db_session,
    )
    assert parent_result.status == "published"
    parent_release = _release_for(db_session, parent_spec.dataset_slug)
    parent = _facility_by_entity(db_session, parent_release, "entity-parent")

    child_spec = _spec(token=token, agency_code=child_agency, dataset_slug=f"campus-child-{token}")
    child_result = run_ingestion(
        spec=child_spec,
        adapter=_ScriptedAdapter(
            [
                _candidate(
                    key="child",
                    name="Synthetic University College of Testing",
                    facility_kind="facility_unit",
                    parent=ParentRef(
                        agency_code=parent_agency,
                        source_entity_id="entity-parent",
                        display_name="Synthetic University",
                    ),
                )
            ]
        ),
        session=db_session,
    )
    assert child_result.status == "published"
    assert child_result.stats["relationships"] == 1

    child_release = _release_for(db_session, child_spec.dataset_slug)
    child = _facility_by_entity(db_session, child_release, "entity-child")
    assert child.facility_kind == "facility_unit"
    assert child.id != parent.id

    relationship = db_session.scalars(
        select(FacilityRelationship).where(
            FacilityRelationship.subject_facility_id == parent.id,
            FacilityRelationship.object_facility_id == child.id,
            FacilityRelationship.relationship_type == "PARENT_OF",
        )
    ).one()
    assert relationship.evidence is not None
    assert relationship.evidence["parent_source_entity_id"] == "entity-parent"
    assert relationship.evidence["child_source_entity_id"] == "entity-child"
    assert relationship.source_record_id is not None

    # The child inherits the parent's registry identity as context. The parent
    # refs stay on the parent object; they are never copied into the child's
    # own source links.
    detail = get_json(client, f"/v1/facilities/{child.slug}")
    assert detail["parent"]["id"] == str(parent.id)
    assert {ref["agency_code"] for ref in detail["parent"]["source_refs"]} == {parent_agency}
    assert {ref["agency_code"] for ref in detail["source_refs"]} == {child_agency}

    # List cards carry a compact parent link so the directory can show the
    # hierarchy without fetching every child's detail record.
    listing = get_json(client, "/v1/facilities", q=child.display_name, limit=20)
    child_summary = next(item for item in listing["items"] if item["id"] == str(child.id))
    assert child_summary["parent"] == {
        "id": str(parent.id),
        "slug": parent.slug,
        "display_name": parent.display_name,
        "relationship_type": "PARENT_OF",
    }


def test_replayed_campus_release_keeps_one_relationship(db_session) -> None:
    token = uuid.uuid4().hex[:10]
    parent_agency = f"test-replay-parent-{token}"
    child_agency = f"test-replay-child-{token}"

    parent_spec = _spec(
        token=token, agency_code=parent_agency, dataset_slug=f"replay-parent-{token}"
    )
    run_ingestion(
        spec=parent_spec,
        adapter=_ScriptedAdapter([_candidate(key="parent", name="Replay University")]),
        session=db_session,
    )
    parent_release = _release_for(db_session, parent_spec.dataset_slug)
    parent = _facility_by_entity(db_session, parent_release, "entity-parent")

    child_spec = _spec(token=token, agency_code=child_agency, dataset_slug=f"replay-child-{token}")
    child_candidate = _candidate(
        key="child",
        name="Replay University College of Testing",
        facility_kind="facility_unit",
        parent=ParentRef(agency_code=parent_agency, source_entity_id="entity-parent"),
    )
    first = run_ingestion(
        spec=child_spec,
        adapter=_ScriptedAdapter([child_candidate]),
        session=db_session,
    )
    assert first.status == "published"
    assert first.stats["relationships"] == 1

    second = run_ingestion(
        spec=child_spec,
        adapter=_ScriptedAdapter([child_candidate]),
        session=db_session,
        reprocess=True,
    )
    assert second.status == "published"
    assert second.stats["relationships"] == 0

    relationship_count = db_session.scalar(
        select(func.count())
        .select_from(FacilityRelationship)
        .where(
            FacilityRelationship.subject_facility_id == parent.id,
            FacilityRelationship.relationship_type == "PARENT_OF",
        )
    )
    assert relationship_count == 1


def test_crosswalked_campus_unit_reuses_the_existing_facility(db_session) -> None:
    token = uuid.uuid4().hex[:10]
    registry_agency = f"test-crosswalk-registry-{token}"
    enrichment_agency = f"test-crosswalk-wiki-{token}"

    registry_spec = _spec(
        token=token, agency_code=registry_agency, dataset_slug=f"crosswalk-registry-{token}"
    )
    registry_result = run_ingestion(
        spec=registry_spec,
        adapter=_ScriptedAdapter(
            [
                _candidate(key="parent", name="Crosswalk University"),
                _candidate(key="existing-child", name="Crosswalk University College"),
            ]
        ),
        session=db_session,
    )
    assert registry_result.status == "published"
    registry_release = _release_for(db_session, registry_spec.dataset_slug)
    parent = _facility_by_entity(db_session, registry_release, "entity-parent")
    existing_child = _facility_by_entity(db_session, registry_release, "entity-existing-child")

    enrichment_spec = _spec(
        token=token, agency_code=enrichment_agency, dataset_slug=f"crosswalk-wiki-{token}"
    )
    enrichment_result = run_ingestion(
        spec=enrichment_spec,
        adapter=_ScriptedAdapter(
            [
                _candidate(
                    key="wiki-child",
                    name="Crosswalk University College (Wikipedia)",
                    facility_kind="facility_unit",
                    enrichment_only=True,
                    link_only=True,
                    link_refs=[
                        FacilityRef(
                            agency_code=registry_agency,
                            source_entity_id="entity-existing-child",
                            display_name="Crosswalk University College",
                        )
                    ],
                    parent=ParentRef(
                        agency_code=registry_agency,
                        source_entity_id="entity-parent",
                        display_name="Crosswalk University",
                    ),
                )
            ]
        ),
        session=db_session,
    )
    assert enrichment_result.status == "published"
    assert enrichment_result.stats["facilities_created"] == 0
    assert enrichment_result.stats["relationships"] == 1

    enrichment_release = _release_for(db_session, enrichment_spec.dataset_slug)
    link = db_session.scalars(
        select(FacilitySourceLink)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .where(SourceRecord.release_id == enrichment_release.id)
    ).one()
    assert link.facility_id == existing_child.id
    assert link.match_method == "explicit_crosswalk"

    # The enrichment row must not rename or duplicate the canonical facility.
    db_session.refresh(existing_child)
    assert existing_child.display_name == "Crosswalk University College"
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(Facility)
            .where(Facility.display_name == "Crosswalk University College (Wikipedia)")
        )
        == 0
    )

    relationship = db_session.scalars(
        select(FacilityRelationship).where(
            FacilityRelationship.subject_facility_id == parent.id,
            FacilityRelationship.object_facility_id == existing_child.id,
            FacilityRelationship.relationship_type == "PARENT_OF",
        )
    ).one()
    assert relationship.evidence is not None
    assert relationship.evidence["child_agency_code"] == enrichment_agency


def test_unresolved_parent_keeps_evidence_without_an_orphan_child(db_session) -> None:
    token = uuid.uuid4().hex[:10]
    child_agency = f"test-orphan-child-{token}"
    missing_parent_agency = f"test-missing-parent-{token}"

    child_spec = _spec(token=token, agency_code=child_agency, dataset_slug=f"orphan-child-{token}")
    result = run_ingestion(
        spec=child_spec,
        adapter=_ScriptedAdapter(
            [
                _candidate(
                    key="orphan",
                    name="Orphan University College",
                    facility_kind="facility_unit",
                    parent=ParentRef(
                        agency_code=missing_parent_agency,
                        source_entity_id="entity-does-not-exist",
                        display_name="Missing University",
                    ),
                )
            ]
        ),
        session=db_session,
    )
    assert result.status == "published"
    assert result.stats["unresolved"] == 1
    assert result.stats["facilities_created"] == 0

    release = _release_for(db_session, child_spec.dataset_slug)
    issue = db_session.scalars(
        select(QualityIssue).where(
            QualityIssue.release_id == release.id,
            QualityIssue.issue_code == "unresolved_parent_facility",
        )
    ).one()
    assert issue.severity == "error"
    assert issue.details is not None
    assert issue.details["parent_source_entity_id"] == "entity-does-not-exist"

    # The source record is retained as evidence, but no orphan facility exists.
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(SourceRecord)
            .where(SourceRecord.release_id == release.id)
        )
        == 1
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(Facility)
            .where(Facility.display_name == "Orphan University College")
        )
        == 0
    )
