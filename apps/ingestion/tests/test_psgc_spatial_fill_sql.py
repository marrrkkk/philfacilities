"""PostGIS spatial lookup must agree with the Shapely reference index."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
import shapely
from geoalchemy2.elements import WKTElement
from philfacilities_core.db.models import (
    AdministrativeUnit,
    Facility,
    FacilityLocation,
    OsmAdminBoundary,
)
from philfacilities_ingest.domain.psgc_fill import GeographyIndex
from philfacilities_ingest.domain.psgc_spatial_fill import (
    BoundaryFeature,
    BoundaryIndex,
    load_sql_boundary_lookups,
)

pytestmark = pytest.mark.integration


def test_subdivided_postgis_lookup_matches_shapely(db_session) -> None:
    units = [
        AdministrativeUnit(
            psgc_code="0100000000",
            name="Ilocos Norte",
            geographic_level="province",
            parent_psgc_code=None,
        ),
        AdministrativeUnit(
            psgc_code="0100100000",
            name="Adams",
            geographic_level="municipality",
            parent_psgc_code="0100000000",
        ),
    ]
    geography = GeographyIndex(units)
    province = WKTElement(
        "POLYGON((119.5 17.5, 121.5 17.5, 121.5 13.5, 119.5 13.5, 119.5 17.5))", srid=4326
    )
    city = WKTElement(
        "POLYGON((120.0 15.0, 121.0 15.0, 121.0 14.0, 120.0 14.0, 120.0 15.0))", srid=4326
    )
    rows = [
        OsmAdminBoundary(
            osm_type="R",
            osm_id=1,
            admin_level=4,
            psgc_code="0100000000",
            geographic_level="province",
            geom=province,
            release_label="SYNTHETIC-BOUNDARY",
            source_url="https://example.org/boundary",
            retrieved_at=datetime.now(UTC),
        ),
        OsmAdminBoundary(
            osm_type="R",
            osm_id=2,
            admin_level=6,
            psgc_code="0100100000",
            geographic_level="municipality",
            parent_psgc_code="0100000000",
            geom=city,
            release_label="SYNTHETIC-BOUNDARY",
            source_url="https://example.org/boundary",
            retrieved_at=datetime.now(UTC),
        ),
    ]
    db_session.add_all(rows)
    points = ((14.5, 120.5), (17.0, 120.0), (10.0, 120.0))
    for index, (latitude, longitude) in enumerate(points):
        facility = Facility(
            slug=f"sql-spatial-fill-test-{index}",
            display_name="SQL spatial fill test",
            facility_type="library",
            inclusion_class="GOVERNMENT_FACILITY",
            ownership="government",
            record_status="active_in_registry",
            publication_status="internal",
            is_synthetic=False,
        )
        db_session.add(facility)
        db_session.flush()
        db_session.add(
            FacilityLocation(
                facility_id=facility.id,
                geom=WKTElement(f"POINT({longitude} {latitude})", srid=4326),
                latitude=latitude,
                longitude=longitude,
                precision="source_gps",
                is_current=True,
            )
        )
    db_session.flush()
    reference = BoundaryIndex(
        [
            BoundaryFeature(
                psgc_code="0100000000",
                admin_level=4,
                geographic_level="province",
                parent_psgc_code=None,
                geom=shapely.from_wkt(
                    "POLYGON((119.5 17.5, 121.5 17.5, 121.5 13.5, 119.5 13.5, 119.5 17.5))"
                ),
            ),
            BoundaryFeature(
                psgc_code="0100100000",
                admin_level=6,
                geographic_level="municipality",
                parent_psgc_code="0100000000",
                geom=shapely.from_wkt(
                    "POLYGON((120.0 15.0, 121.0 15.0, 121.0 14.0, 120.0 14.0, 120.0 15.0))"
                ),
            ),
        ],
        geography,
    )
    try:
        sql_lookups, label, boundary_count = load_sql_boundary_lookups(db_session, geography)

        assert boundary_count == 2
        assert label == "SYNTHETIC-BOUNDARY"
        for latitude, longitude in ((14.5, 120.5), (17.0, 120.0), (10.0, 120.0)):
            expected = reference.lookup(latitude, longitude)
            observed = sql_lookups.get(
                (str(float(latitude)), str(float(longitude))),
                type(expected)(expected.outcome),
            )
            assert observed.outcome == expected.outcome
            assert observed.psgc_code == expected.psgc_code
            assert observed.admin_level == expected.admin_level
    finally:
        db_session.rollback()


def test_polygon_validation_corrects_wrong_barangay(db_session, tmp_path) -> None:
    """A HOT-style wrong barangay code is overridden by polygon containment."""
    import json as _json

    from philfacilities_core.db.models import (
        Agency,
        AttributeAssertion,
        Dataset,
        GeographicRelease,
        Release,
        SourceRecord,
    )
    from philfacilities_ingest.domain.psgc_spatial_fill import (
        fill_location_psgc_from_polygons,
    )
    from sqlalchemy import select

    token = uuid.uuid4().hex[:8]
    release = GeographicRelease(
        release_label=f"TEST-POLY-{token}",
        retrieved_at=datetime.now(UTC),
        is_synthetic=False,
    )
    db_session.add(release)
    db_session.flush()
    units = [
        ("0400000000", "Calabarzon", "region", None),
        ("0405600000", "Quezon", "province", "0400000000"),
        ("0405628000", "Mulanay", "municipality", "0405600000"),
        ("0405628013", "Buenavista", "barangay", "0405628000"),
        ("0405628008", "Barangay 2", "barangay", "0405628000"),
        ("0405629000", "Neighbour", "municipality", "0405600000"),
        ("0405629001", "Neighbour Barangay", "barangay", "0405629000"),
    ]
    for code, name, level, parent in units:
        db_session.add(
            AdministrativeUnit(
                release_id=release.id,
                psgc_code=code,
                name=name,
                geographic_level=level,
                parent_psgc_code=parent,
            )
        )
    agency = Agency(name="Polygon validation test agency", short_code=f"poly-{token}")
    db_session.add(agency)
    db_session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug=f"poly-{token}",
        name="Polygon validation test dataset",
        redistribution_status="publicly_available_verified",
        publication_status="published",
        is_public_source=True,
    )
    db_session.add(dataset)
    db_session.flush()
    source_release = Release(
        dataset_id=dataset.id,
        source_release_label=f"POLY-{token}",
        retrieved_at=datetime.now(UTC),
        sha256="3" * 64,
        file_format="json",
        file_size_bytes=2,
        ingestion_status="published",
        terms_review_status="review_required",
        publication_status="blocked",
        parser_version="test",
    )
    db_session.add(source_release)
    db_session.flush()
    record = SourceRecord(
        release_id=source_release.id,
        source_record_key=f"poly-record-{token}",
        row_number_or_page="1",
        raw_payload={},
        raw_record_hash="4" * 64,
        validation_status="valid",
    )
    db_session.add(record)
    db_session.flush()

    locations = {}
    for label, latitude, longitude, psgc_code in (
        ("wrong", 0.5, 1.5, "0405628013"),
        ("outside", 5.0, 5.0, "0405628013"),
        ("nocode", 0.5, 1.5, None),
        ("neighbour", 0.5, 2.5, "0405628013"),
    ):
        facility = Facility(
            slug=f"poly-{label}-{token}",
            display_name="Polygon validation test",
            facility_type="school",
            inclusion_class="GOVERNMENT_FACILITY",
            ownership="government",
            record_status="active_in_registry",
            publication_status="internal",
            is_synthetic=False,
        )
        db_session.add(facility)
        db_session.flush()
        location = FacilityLocation(
            facility_id=facility.id,
            source_record_id=record.id,
            geom=WKTElement(f"POINT({longitude} {latitude})", srid=4326),
            latitude=latitude,
            longitude=longitude,
            precision="map_geocoded",
            method="openstreetmap_bbox_center",
            psgc_code=psgc_code,
            is_current=True,
        )
        db_session.add(location)
        locations[label] = location
    db_session.flush()

    def feature(barangay_id, name, x0, x1):
        return {
            "type": "Feature",
            "properties": {
                "id": barangay_id,
                "name": name,
                "level": "barangay",
                "parent": "405628000",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[x0, 0], [x1, 0], [x1, 1], [x0, 1], [x0, 0]]],
            },
        }

    payload = {
        "type": "FeatureCollection",
        "features": [
            feature("405628013", "Buenavista", 0, 1),
            feature("405628008", "Barangay 2", 1, 2),
        ],
    }
    (tmp_path / "405628000.json").write_text(_json.dumps(payload), encoding="utf-8")
    neighbour_payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "id": "405629001",
                    "name": "Neighbour Barangay",
                    "parent": "405629000",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[2, 0], [3, 0], [3, 1], [2, 1], [2, 0]]],
                },
            }
        ],
    }
    (tmp_path / "405629000.json").write_text(_json.dumps(neighbour_payload), encoding="utf-8")
    (tmp_path / "index.json").write_text(
        _json.dumps(
            {
                "municipalities": [
                    {"id": "405628000", "b": [0, 0, 2, 1]},
                    {"id": "405629000", "b": [2, 0, 3, 1]},
                ]
            }
        ),
        encoding="utf-8",
    )

    stats = fill_location_psgc_from_polygons(db_session, tmp_path, apply=True)

    assert stats.applied >= 2
    db_session.refresh(locations["wrong"])
    db_session.refresh(locations["outside"])
    assert locations["wrong"].psgc_code == "0405628008"
    assert locations["outside"].psgc_code == "0405628000"
    # A pointed location with no code at all fills from bbox-candidate polygons,
    # and a point in the neighbouring municipality overrides (not downgrades).
    assert locations["nocode"].psgc_code == "0405628008"
    assert locations["neighbour"].psgc_code == "0405629001"
    claims = db_session.scalars(
        select(AttributeAssertion).where(
            AttributeAssertion.facility_id == locations["wrong"].facility_id
        )
    ).all()
    assert any(
        claim.normalized_value == "0405628008" and claim.transformation_version == "psgc-polygon-v1"
        for claim in claims
    )

    # The fill commits internally, so roll back nothing: delete every row
    # this test created (dependency order) or later release-listing tests
    # observe the TEST-POLY release as unexpected state.
    facility_ids = [location.facility_id for location in locations.values()]
    claims = db_session.scalars(
        select(AttributeAssertion).where(AttributeAssertion.facility_id.in_(facility_ids))
    ).all()
    for claim in claims:
        db_session.delete(claim)
    db_session.flush()
    for location in locations.values():
        db_session.delete(location)
    db_session.flush()
    for facility_id in facility_ids:
        facility = db_session.get(Facility, facility_id)
        if facility is not None:
            db_session.delete(facility)
    db_session.flush()
    db_session.delete(record)
    db_session.delete(source_release)
    db_session.flush()
    db_session.delete(dataset)
    db_session.flush()
    db_session.commit()
    db_session.delete(agency)
    db_session.flush()
    units_in_db = db_session.scalars(
        select(AdministrativeUnit).where(AdministrativeUnit.release_id == release.id)
    ).all()
    for unit in units_in_db:
        db_session.delete(unit)
    db_session.flush()
    db_session.delete(release)
    db_session.commit()
