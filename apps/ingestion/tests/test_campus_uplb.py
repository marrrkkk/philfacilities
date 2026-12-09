"""The reviewed UPLB manifest and its acceptance invariants."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_ingest.domain.campus import (
    CHILD_PSGC_DIFFERS,
    DEFAULT_CAMPUS_ROOT,
    PSGC_CONFLICT,
    CampusManifest,
    campus_coverage_report,
    load_campus_manifests,
    reconcile_campuses,
)
from philfacilities_ingest.sources.adapters.wikipedia_campus import CAMPUS_SEEDS
from sqlalchemy import func, select

pytestmark = pytest.mark.integration

UPLB_PSGC = "0403411012"
CPAF_PSGC = "0403411004"


@pytest.fixture(autouse=True)
def _rollback(db_session):
    yield
    db_session.rollback()


def _suffix() -> str:
    return uuid.uuid4().hex[:10]


def _facility(session, *, name: str, facility_kind: str = "facility") -> Facility:
    suffix = _suffix()
    facility = Facility(
        slug=f"{name.lower().replace(' ', '-')}-{suffix}",
        display_name=f"{name} {suffix}",
        facility_type="school",
        facility_subtype="HIGHER_EDUCATION_INSTITUTION",
        facility_kind=facility_kind,
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="government",
        ownership_type="PUBLIC_EDUCATIONAL_INSTITUTION",
        operator_type="PUBLIC_EDUCATIONAL_INSTITUTION",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=True,
    )
    session.add(facility)
    session.flush()
    return facility


def _link(
    session,
    facility: Facility,
    *,
    agency_code: str,
    source_entity_id: str,
) -> None:
    suffix = _suffix()
    agency = session.scalars(select(Agency).where(Agency.short_code == agency_code)).first()
    if agency is None:
        agency = Agency(
            name=f"Campus test agency {agency_code} {suffix}",
            short_code=agency_code,
            publisher_type="government",
        )
        session.add(agency)
        session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug=f"campus-uplb-{agency_code}-{suffix}",
        name="Campus UPLB test dataset",
        publication_status="published",
        redistribution_status="publicly_available_verified",
        authority_level="official",
    )
    session.add(dataset)
    session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label=f"CAMPUS-UPLB-{suffix}",
        retrieved_at=datetime.now(UTC),
        sha256=uuid.uuid4().hex * 2,
        ingestion_status="published",
        publication_status="published",
    )
    session.add(release)
    session.flush()
    record = SourceRecord(
        release_id=release.id,
        source_record_key=f"campus-uplb-record-{suffix}",
        raw_payload={"name": facility.display_name},
        raw_record_hash=uuid.uuid4().hex * 2,
    )
    session.add(record)
    session.flush()
    session.add(
        FacilitySourceLink(
            facility_id=facility.id,
            source_record_id=record.id,
            source_entity_id=source_entity_id,
            match_method="exact",
            match_status="accepted",
        )
    )
    session.flush()


def _location(
    session,
    facility: Facility,
    *,
    latitude: float | None = 14.16,
    longitude: float | None = 121.24,
    psgc_code: str | None = None,
) -> FacilityLocation:
    location = FacilityLocation(
        facility_id=facility.id,
        latitude=latitude,
        longitude=longitude,
        precision="map_geocoded" if latitude is not None else "unknown",
        method="test",
        psgc_code=psgc_code,
        review_status="source_supplied",
        is_current=True,
    )
    session.add(location)
    session.flush()
    return location


def _current(session, facility: Facility) -> FacilityLocation | None:
    return session.scalars(
        select(FacilityLocation).where(
            FacilityLocation.facility_id == facility.id,
            FacilityLocation.is_current.is_(True),
        )
    ).first()


def _manifest(campus_key: str) -> CampusManifest:
    manifests = load_campus_manifests(DEFAULT_CAMPUS_ROOT)
    return next(manifest for manifest in manifests if manifest.campus_key == campus_key)


def _uplb_manifest() -> CampusManifest:
    return _manifest("uplb")


def _ust_manifest() -> CampusManifest:
    return _manifest("ust")


def _seed_manifest(
    session,
    manifest: CampusManifest,
    *,
    parent_name: str,
    unit_prefix: str,
    child_psgc: str | None,
) -> tuple[Facility, dict[str, Facility]]:
    parent = _facility(session, name=parent_name)
    for ref in manifest.parent["refs"]:
        _link(
            session,
            parent,
            agency_code=ref["agency_code"],
            source_entity_id=ref["source_entity_id"],
        )
    _location(session, parent, psgc_code=None)

    units: dict[str, Facility] = {}
    for unit in manifest.units:
        child = _facility(session, name=f"{unit_prefix} {unit['unit_key']}")
        units[unit["unit_key"]] = child
        for ref in unit["refs"]:
            _link(
                session,
                child,
                agency_code=ref["agency_code"],
                source_entity_id=ref["source_entity_id"],
            )
        _location(session, child, psgc_code=child_psgc)
    return parent, units


def _seed_uplb(session) -> tuple[CampusManifest, Facility, dict[str, Facility]]:
    manifest = _uplb_manifest()
    parent, units = _seed_manifest(
        session,
        manifest,
        parent_name="Synthetic UPLB Parent",
        unit_prefix="Synthetic UPLB",
        child_psgc=None,
    )
    # Keep one child's own PSGC so inheritance and conflict warnings stay covered.
    current = _current(session, units["cpaf"])
    assert current is not None
    current.psgc_code = CPAF_PSGC
    session.flush()
    return manifest, parent, units


def _seed_ust(session) -> tuple[CampusManifest, Facility, dict[str, Facility]]:
    manifest = _ust_manifest()
    parent, units = _seed_manifest(
        session,
        manifest,
        parent_name="Synthetic UST Parent",
        unit_prefix="Synthetic UST",
        child_psgc=None,
    )
    return manifest, parent, units


def _reconcile_uplb(session):
    return reconcile_campuses(session, _uplb_manifest().path, apply=True)


def _reconcile_ust(session):
    return reconcile_campuses(session, _ust_manifest().path, apply=True)


def _parent_children(session, parent: Facility) -> list[Facility]:
    return list(
        session.scalars(
            select(Facility)
            .join(
                FacilityRelationship,
                FacilityRelationship.object_facility_id == Facility.id,
            )
            .where(
                FacilityRelationship.subject_facility_id == parent.id,
                FacilityRelationship.relationship_type == "PARENT_OF",
            )
        ).all()
    )


def test_uplb_has_eleven_children(db_session) -> None:
    _manifest, parent, _units = _seed_uplb(db_session)
    result = _reconcile_uplb(db_session)
    assert result["totals"]["created_facilities"] == 0
    assert result["totals"]["created_edges"] == 11
    children = _parent_children(db_session, parent)
    assert len(children) == 11


def test_uplb_existing_units_linked_not_created(db_session) -> None:
    _manifest, parent, units = _seed_uplb(db_session)
    result = _reconcile_uplb(db_session)
    assert result["totals"]["created_facilities"] == 0

    linked = {child.id for child in _parent_children(db_session, parent)}
    assert units["cpaf"].id in linked
    assert units["graduate-school"].id in linked
    assert len(linked) == 11

    cpaf = db_session.get(Facility, units["cpaf"].id)
    graduate = db_session.get(Facility, units["graduate-school"].id)
    assert cpaf is not None and cpaf.facility_kind == "facility"
    assert graduate is not None and graduate.facility_kind == "facility"


def test_uplb_has_one_parent(db_session) -> None:
    manifest, parent, _units = _seed_uplb(db_session)
    _reconcile_uplb(db_session)

    resolved = set()
    for ref in manifest.parent["refs"]:
        facility_id = db_session.scalar(
            select(FacilitySourceLink.facility_id)
            .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
            .join(Release, Release.id == SourceRecord.release_id)
            .join(Dataset, Dataset.id == Release.dataset_id)
            .join(Agency, Agency.id == Dataset.agency_id)
            .where(
                Agency.short_code == ref["agency_code"],
                FacilitySourceLink.source_entity_id == ref["source_entity_id"],
            )
        )
        resolved.add(facility_id)
    assert resolved == {parent.id}
    assert len(_parent_children(db_session, parent)) == 11


def test_uplb_has_one_cas(db_session) -> None:
    _manifest, _parent, units = _seed_uplb(db_session)
    _reconcile_uplb(db_session)
    cas_id = units["cas"].id
    count = db_session.scalar(
        select(func.count(FacilitySourceLink.id)).where(
            FacilitySourceLink.source_entity_id == "wikipedia:en:17747734"
        )
    )
    assert count == 1
    assert db_session.get(Facility, cas_id).record_status != "merged"


def test_uplb_cas_is_the_wikipedia_child(db_session) -> None:
    _manifest, parent, units = _seed_uplb(db_session)
    cas = units["cas"]
    # Phase 3 moved both OSM CAS refs onto the Wikipedia child. The manifest
    # names only the Wikipedia ref, so all three must still resolve to one row.
    _link(db_session, cas, agency_code="osm", source_entity_id="osm:relation/3018368")
    _link(db_session, cas, agency_code="osm", source_entity_id="osm:way/227117664")
    _reconcile_uplb(db_session)

    resolved = set(
        db_session.scalars(
            select(FacilitySourceLink.facility_id).where(
                FacilitySourceLink.source_entity_id.in_(
                    [
                        "wikipedia:en:17747734",
                        "osm:relation/3018368",
                        "osm:way/227117664",
                    ]
                )
            )
        ).all()
    )
    assert resolved == {cas.id}
    assert cas.id in {child.id for child in _parent_children(db_session, parent)}


def test_uplb_children_have_psgc(db_session) -> None:
    _manifest, parent, units = _seed_uplb(db_session)
    result = _reconcile_uplb(db_session)
    assert result["totals"]["created_locations"] == 11  # parent and the ten unset children

    children = _parent_children(db_session, parent)
    assert len(children) == 11
    assert all(_current(db_session, child).psgc_code for child in children)
    assert _current(db_session, parent).psgc_code == UPLB_PSGC
    assert _current(db_session, units["cpaf"]).psgc_code == CPAF_PSGC
    warnings = [warning["code"] for campus in result["campuses"] for warning in campus["warnings"]]
    assert CHILD_PSGC_DIFFERS in warnings


def test_reconcile_is_idempotent(db_session) -> None:
    _manifest, parent, _units = _seed_uplb(db_session)
    first = _reconcile_uplb(db_session)
    second = _reconcile_uplb(db_session)
    assert first["totals"]["created_edges"] == 11
    for key in (
        "created_facilities",
        "created_links",
        "created_locations",
        "created_edges",
        "retracted_edges",
    ):
        assert second["totals"][key] == 0, key
    assert len(_parent_children(db_session, parent)) == 11
    assert (
        db_session.scalar(
            select(func.count(FacilityLocation.id)).where(
                FacilityLocation.facility_id == parent.id,
                FacilityLocation.is_current.is_(True),
            )
        )
        == 1
    )


def test_uplb_code_seed_retired() -> None:
    seed = next(seed for seed in CAMPUS_SEEDS if seed.key == "uplb")
    assert seed.writes_parent_edges is False


def test_ust_has_fourteen_children(db_session) -> None:
    _manifest, parent, units = _seed_ust(db_session)
    result = _reconcile_ust(db_session)
    assert result["totals"]["created_facilities"] == 0
    assert result["totals"]["created_edges"] == 14
    children = _parent_children(db_session, parent)
    assert {child.id for child in children} == {unit.id for unit in units.values()}
    assert len(children) == 14


def test_ust_has_one_parent(db_session) -> None:
    manifest, parent, _units = _seed_ust(db_session)
    _reconcile_ust(db_session)

    resolved = set()
    for ref in manifest.parent["refs"]:
        facility_id = db_session.scalar(
            select(FacilitySourceLink.facility_id)
            .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
            .join(Release, Release.id == SourceRecord.release_id)
            .join(Dataset, Dataset.id == Release.dataset_id)
            .join(Agency, Agency.id == Dataset.agency_id)
            .where(
                Agency.short_code == ref["agency_code"],
                FacilitySourceLink.source_entity_id == ref["source_entity_id"],
            )
        )
        resolved.add(facility_id)
    assert resolved == {parent.id}
    assert len(_parent_children(db_session, parent)) == 14


def test_ust_children_have_psgc(db_session) -> None:
    manifest, parent, _units = _seed_ust(db_session)
    result = _reconcile_ust(db_session)
    assert result["totals"]["created_locations"] == 15  # parent and the fourteen children

    children = _parent_children(db_session, parent)
    assert len(children) == 14
    assert manifest.parent["psgc_code"] == "1380606076"
    assert _current(db_session, parent).psgc_code == "1380606076"
    assert all(_current(db_session, child).psgc_code == "1380606076" for child in children)


def test_ust_reconcile_is_idempotent(db_session) -> None:
    _manifest, parent, _units = _seed_ust(db_session)
    first = _reconcile_ust(db_session)
    second = _reconcile_ust(db_session)
    assert first["totals"]["created_edges"] == 14
    for key in (
        "created_facilities",
        "created_links",
        "created_locations",
        "created_edges",
        "retracted_edges",
    ):
        assert second["totals"][key] == 0, key
    assert len(_parent_children(db_session, parent)) == 14


def test_ust_coverage_surfaces_incomplete_official_list(db_session) -> None:
    _manifest, _parent, _units = _seed_ust(db_session)
    _reconcile_ust(db_session)
    report = campus_coverage_report(db_session, _ust_manifest().path)
    ust = next(
        candidate
        for candidate in report["candidates"]
        if candidate["candidate_key"] == "manifest:ust"
    )
    assert ust["class"] == "linked"
    assert ust["child_count"] == 14
    assert ust["missing_evidence"]
    assert any("Graduate School" in item for item in ust["missing_evidence"])
    assert any(warning["code"] == "CAMPUS_OFFICIAL_LIST_INCOMPLETE" for warning in ust["warnings"])


def test_ust_code_seed_retired() -> None:
    seed = next(seed for seed in CAMPUS_SEEDS if seed.key == "ust")
    assert seed.writes_parent_edges is False


def test_uplb_and_ust_reconcile_together(db_session, tmp_path) -> None:
    _manifest, uplb_parent, _uplb_units = _seed_uplb(db_session)
    _manifest, ust_parent, _ust_units = _seed_ust(db_session)
    manifests = tmp_path / "campuses"
    manifests.mkdir()
    for name in ("uplb.json", "ust.json"):
        (manifests / name).write_text(
            (DEFAULT_CAMPUS_ROOT / name).read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    result = reconcile_campuses(db_session, manifests, apply=True)
    assert result["totals"]["created_edges"] == 25
    assert len(_parent_children(db_session, uplb_parent)) == 11
    assert len(_parent_children(db_session, ust_parent)) == 14


def test_coverage_classifies_every_candidate(db_session) -> None:
    _manifest, parent, _units = _seed_uplb(db_session)
    _reconcile_uplb(db_session)
    report = campus_coverage_report(db_session, _uplb_manifest().path)
    assert report["candidates"]
    for candidate in report["candidates"]:
        assert candidate["class"] in {"linked", "single_unit", "unresolved", "not_a_campus"}
        assert candidate["reason"]
        assert candidate["evidence"]
    uplb = next(
        candidate
        for candidate in report["candidates"]
        if candidate["candidate_key"] == "manifest:uplb"
    )
    assert uplb["class"] == "linked"
    assert uplb["child_count"] == 11
    assert uplb["parent"]["facility_id"] == str(parent.id)


def test_parent_psgc_conflict_is_declared_before_writes(db_session) -> None:
    _manifest, parent, _units = _seed_uplb(db_session)
    location = _current(db_session, parent)
    location.psgc_code = "1111111111"
    db_session.flush()

    from philfacilities_ingest.domain.campus import CampusError, plan_campuses

    with pytest.raises(CampusError) as exc:
        plan_campuses(db_session, load_campus_manifests(_uplb_manifest().path))
    assert exc.value.code == PSGC_CONFLICT
