"""PostGIS spatial lookup must agree with the Shapely reference index."""

from __future__ import annotations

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
