"""Spatial PSGC resolution from OSM administrative boundaries."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import philfacilities_ingest.domain.psgc_spatial_fill as spatial
from shapely.geometry import box


def _unit(
    code: str,
    name: str,
    level: str,
    parent: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        psgc_code=code,
        name=name,
        geographic_level=level,
        parent_psgc_code=parent,
        correspondence_code=None,
    )


UNITS = [
    _unit("0100000000", "Region", "region"),
    _unit("0100100000", "Province", "province", "0100000000"),
    _unit("0100101000", "Municipality", "municipality", "0100100000"),
    _unit("0100101001", "Barangay One", "barangay", "0100101000"),
    _unit("0100101002", "Barangay Two", "barangay", "0100101000"),
    _unit("0100102000", "Other Municipality", "municipality", "0100100000"),
]
GEOGRAPHY = spatial.GeographyIndex(UNITS)


def _feature(
    code: str,
    admin_level: int,
    geometry,
    level: str,
    parent: str | None = None,
) -> spatial.BoundaryFeature:
    return spatial.BoundaryFeature(
        psgc_code=code,
        admin_level=admin_level,
        geographic_level=level,
        parent_psgc_code=parent,
        geom=geometry,
    )


FEATURES = [
    _feature("0100000000", 3, box(0, 0, 10, 10), "region"),
    _feature("0100100000", 4, box(0, 0, 5, 5), "province", "0100000000"),
    _feature("0100101000", 6, box(0, 0, 4, 4), "municipality", "0100100000"),
    _feature("0100101001", 10, box(0, 0, 2, 2), "barangay", "0100101000"),
    _feature("0100101002", 10, box(2, 2, 4, 4), "barangay", "0100101000"),
]
INDEX = spatial.BoundaryIndex(FEATURES, GEOGRAPHY)


def test_deepest_containing_boundary_wins():
    lookup = INDEX.lookup(1, 1)
    assert lookup.outcome == "resolved"
    assert lookup.psgc_code == "0100101001"
    assert lookup.admin_level == 10


def test_a_point_outside_every_boundary_stays_unknown():
    lookup = INDEX.lookup(20, 20)
    assert lookup.outcome == spatial.NO_BOUNDARY
    decision = spatial.classify(None, lookup, GEOGRAPHY)
    assert decision.outcome == spatial.NO_BOUNDARY
    assert decision.psgc_code is None


def test_null_code_is_filled_from_map_containment():
    decision = spatial.classify(None, INDEX.lookup(1, 1), GEOGRAPHY)
    assert decision.outcome == spatial.FILL
    assert decision.psgc_code == "0100101001"
    assert decision.method == "osm_boundary_containment"


def test_more_specific_map_code_only_refines_when_enabled():
    lookup = INDEX.lookup(1, 1)
    planned = spatial.classify("0100101000", lookup, GEOGRAPHY)
    applied = spatial.classify("0100101000", lookup, GEOGRAPHY, refine=True)
    assert planned.outcome == spatial.REFINE_AVAILABLE
    assert planned.psgc_code == "0100101001"
    assert applied.outcome == spatial.REFINE
    assert applied.method == "osm_boundary_refinement"


def test_existing_code_is_only_replaced_by_a_more_specific_map_unit():
    lookup = INDEX.lookup(1, 1)
    assert spatial.classify("0100101000", lookup, GEOGRAPHY, refine=True).outcome == spatial.REFINE
    assert (
        spatial.classify("0100101002", lookup, GEOGRAPHY, refine=True).outcome == spatial.CONFLICT
    )
    assert (
        spatial.classify("0100102000", lookup, GEOGRAPHY, refine=True).outcome == spatial.CONFLICT
    )

    coarser = spatial.classify(
        "0100101001",
        INDEX.lookup(4.5, 4.5),
        GEOGRAPHY,
        refine=True,
    )
    assert coarser.outcome == spatial.CURRENT_MORE_SPECIFIC


def test_prefer_map_overrides_same_level_and_different_branch_codes():
    lookup = INDEX.lookup(1, 1)
    same_level = spatial.classify("0100101002", lookup, GEOGRAPHY, prefer_map=True)
    different_branch = spatial.classify("0100102000", lookup, GEOGRAPHY, prefer_map=True)
    for decision in (same_level, different_branch):
        assert decision.outcome == spatial.OVERRIDE
        assert decision.psgc_code == "0100101001"
        assert decision.method == "osm_boundary_override"


def test_prefer_map_refines_and_never_downgrades_a_more_specific_source_code():
    assert (
        spatial.classify("0100101000", INDEX.lookup(1, 1), GEOGRAPHY, prefer_map=True).outcome
        == spatial.REFINE
    )
    coarser = spatial.classify("0100101001", INDEX.lookup(4.5, 4.5), GEOGRAPHY, prefer_map=True)
    assert coarser.outcome == spatial.CURRENT_MORE_SPECIFIC


def test_prefer_map_leaves_undeterminable_map_outcomes_unknown():
    outside = spatial.classify(None, INDEX.lookup(20, 20), GEOGRAPHY, prefer_map=True)
    assert outside.outcome == spatial.NO_BOUNDARY
    assert outside.psgc_code is None

    features = [
        _feature("0100101001", 10, box(0, 0, 2, 2), "barangay", "0100101000"),
        _feature("0100101002", 10, box(0, 0, 2, 2), "barangay", "0100101000"),
    ]
    overlapping = spatial.BoundaryIndex(features, GEOGRAPHY).lookup(1, 1)
    assert overlapping.outcome == spatial.POLYGON_CONFLICT
    assert spatial.classify(None, overlapping, GEOGRAPHY, prefer_map=True).psgc_code is None


def test_overlapping_boundaries_with_different_codes_are_a_polygon_conflict():
    features = [
        _feature("0100101001", 10, box(0, 0, 2, 2), "barangay", "0100101000"),
        _feature("0100101002", 10, box(0, 0, 2, 2), "barangay", "0100101000"),
    ]
    lookup = spatial.BoundaryIndex(features, GEOGRAPHY).lookup(1, 1)
    assert lookup.outcome == spatial.POLYGON_CONFLICT
    assert lookup.psgc_code is None


def test_a_containing_boundary_outside_the_hierarchy_is_inconsistent():
    features = [
        _feature("0100102000", 6, box(0, 0, 4, 4), "municipality", "0100100000"),
        _feature("0100101001", 10, box(0, 0, 2, 2), "barangay", "0100101000"),
    ]
    lookup = spatial.BoundaryIndex(features, GEOGRAPHY).lookup(1, 1)
    assert lookup.outcome == spatial.INCONSISTENT


def test_map_fill_writes_a_derived_source_linked_assertion():
    facility_id = uuid.uuid4()
    record_id = uuid.uuid4()
    location = SimpleNamespace(
        facility_id=facility_id,
        source_record_id=record_id,
        psgc_code=None,
        latitude=Decimal("1.0"),
        longitude=Decimal("1.0"),
    )
    session = SimpleNamespace(added=[])
    session.add = session.added.append
    decision = spatial.classify(None, INDEX.lookup(1, 1), GEOGRAPHY)

    assert spatial._apply_decision(session, location, decision, set()) is True
    assert location.psgc_code == "0100101001"
    assertion = session.added[0]
    assert assertion.facility_id == facility_id
    assert assertion.source_record_id == record_id
    assert assertion.attribute_name == "psgc_code"
    assert assertion.source_field == "geom"
    assert assertion.normalized_value == "0100101001"
    assert assertion.transformation_version == "psgc-spatial-v1"
    assert assertion.review_status == "derived"


def test_map_fill_requires_a_source_record_for_the_assertion():
    location = SimpleNamespace(
        facility_id=uuid.uuid4(),
        source_record_id=None,
        psgc_code=None,
        latitude=Decimal("1.0"),
        longitude=Decimal("1.0"),
    )
    session = SimpleNamespace(added=[])
    session.add = session.added.append
    decision = spatial.classify(None, INDEX.lookup(1, 1), GEOGRAPHY)

    assert spatial._apply_decision(session, location, decision, set()) is False
    assert location.psgc_code is None
    assert session.added == []


def _write_mulanay_polygons(tmp_path):
    import json

    def feature(barangay_id: str, name: str, x0: float, x1: float):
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
    (tmp_path / "405628000.json").write_text(json.dumps(payload), encoding="utf-8")
    return tmp_path


MULANAY_UNITS = [
    _unit("0400000000", "Calabarzon", "region"),
    _unit("0405600000", "Quezon", "province", "0400000000"),
    _unit("0405628000", "Mulanay", "municipality", "0405600000"),
    _unit("0405628013", "Buenavista", "barangay", "0405628000"),
    _unit("0405628008", "Barangay 2", "barangay", "0405628000"),
]


def test_load_barangay_polygons_maps_nine_digit_ids_to_psgc_codes(tmp_path):
    _write_mulanay_polygons(tmp_path)
    features = spatial.load_barangay_polygons(tmp_path, "0405628000")
    assert {feature.psgc_code for feature in features} == {"0405628013", "0405628008"}
    assert all(
        feature.admin_level == 10
        and feature.geographic_level == "barangay"
        and feature.parent_psgc_code == "0405628000"
        for feature in features
    )
    assert spatial.load_barangay_polygons(tmp_path, "0405699000") == []


def test_load_barangay_polygons_finds_ten_digit_atlas_files(tmp_path):
    """Regions >= 10 ship 10-digit filenames (e.g. Romblon's 1705910000.json).

    Stripping the first PSGC digit unconditionally looked for 705910000.json,
    so every municipality in those regions was skipped as "no boundary" and
    pointed facilities kept an unknown barangay despite having coordinates.
    """
    import json

    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"id": "1705910030", "name": "Sawang", "parent": "1705910000"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
                },
            }
        ],
    }
    (tmp_path / "1705910000.json").write_text(json.dumps(payload), encoding="utf-8")
    features = spatial.load_barangay_polygons(tmp_path, "1705910000")
    assert {feature.psgc_code for feature in features} == {"1705910030"}
    assert features[0].parent_psgc_code == "1705910000"


def test_polygon_validation_overrides_wrong_barangay(tmp_path):
    _write_mulanay_polygons(tmp_path)
    geography = spatial.GeographyIndex(MULANAY_UNITS)
    index = spatial.BoundaryIndex(spatial.load_barangay_polygons(tmp_path, "0405628000"), geography)
    # Point (lon 1.5, lat 0.5) lies in Barangay 2, not claimed Buenavista.
    decision = spatial.polygon_validation_decision("0405628013", index, geography, 0.5, 1.5)
    assert decision.outcome == spatial.OVERRIDE
    assert decision.psgc_code == "0405628008"


def test_polygon_validation_downgrades_when_outside_all_polygons(tmp_path):
    _write_mulanay_polygons(tmp_path)
    geography = spatial.GeographyIndex(MULANAY_UNITS)
    index = spatial.BoundaryIndex(spatial.load_barangay_polygons(tmp_path, "0405628000"), geography)
    decision = spatial.polygon_validation_decision("0405628013", index, geography, 5.0, 5.0)
    assert decision.outcome == spatial.OVERRIDE
    assert decision.psgc_code == "0405628000"
    assert decision.method == "psgc_polygon_downgrade"


def test_polygon_refines_municipality_code_to_containing_barangay(tmp_path):
    """A pointed facility already at municipality level refines to its barangay."""
    _write_mulanay_polygons(tmp_path)
    geography = spatial.GeographyIndex(MULANAY_UNITS)
    index = spatial.BoundaryIndex(spatial.load_barangay_polygons(tmp_path, "0405628000"), geography)
    # Point (lon 1.5, lat 0.5) lies in Barangay 2; current code is the municipality.
    decision = spatial.polygon_validation_decision("0405628000", index, geography, 0.5, 1.5)
    assert decision.outcome == spatial.REFINE
    assert decision.psgc_code == "0405628008"
    assert decision.method == "psgc_polygon_refinement"


def test_polygon_keeps_municipality_when_point_outside_all_polygons(tmp_path):
    _write_mulanay_polygons(tmp_path)
    geography = spatial.GeographyIndex(MULANAY_UNITS)
    index = spatial.BoundaryIndex(spatial.load_barangay_polygons(tmp_path, "0405628000"), geography)
    decision = spatial.polygon_validation_decision("0405628000", index, geography, 5.0, 5.0)
    assert decision.outcome == spatial.SAME
    assert decision.psgc_code == "0405628000"


def test_municipality_bboxes_come_from_atlas_index(tmp_path):
    """Coarse/null codes locate their municipality file via index.json bboxes."""
    import json

    geo_root = tmp_path / "geo"
    (geo_root / "m").mkdir(parents=True)
    (geo_root / "index.json").write_text(
        json.dumps(
            {
                "municipalities": [
                    {"id": "405628000", "name": "Mulanay", "b": [121.0, 13.0, 122.0, 14.0]},
                    {"id": "1705910000", "name": "Romblon", "b": [122.23, 12.478, 122.327, 12.671]},
                    {"id": "999", "name": "No bbox"},
                ]
            }
        ),
        encoding="utf-8",
    )
    bboxes = spatial.load_municipality_bboxes(geo_root / "m")
    assert dict(bboxes)["0405628000"] == (121.0, 13.0, 122.0, 14.0)
    assert dict(bboxes)["1705910000"] == (122.23, 12.478, 122.327, 12.671)
    assert len(bboxes) == 2
    assert spatial.municipality_codes_containing(bboxes, 12.547002, 122.261189) == ["1705910000"]
    assert spatial.load_municipality_bboxes(tmp_path / "nowhere") == []


def test_polygon_containment_fills_refines_and_overrides_any_level():
    """A containing barangay resolves null, province, and wrong-branch codes."""
    geography = spatial.GeographyIndex(MULANAY_UNITS)
    lookup = spatial.BoundaryLookup("resolved", psgc_code="0405628008", admin_level=10)

    filled = spatial.polygon_containment_decision(None, lookup, geography)
    assert filled.outcome == spatial.FILL
    assert filled.psgc_code == "0405628008"
    assert filled.method == "psgc_polygon_fill"

    refined = spatial.polygon_containment_decision("0405600000", lookup, geography)
    assert refined.outcome == spatial.REFINE
    assert refined.method == "psgc_polygon_refinement"

    same = spatial.polygon_containment_decision("0405628008", lookup, geography)
    assert same.outcome == spatial.SAME

    outside = spatial.polygon_containment_decision(
        "0405628000", spatial.BoundaryLookup(spatial.NO_BOUNDARY), geography
    )
    assert outside.outcome == spatial.NO_BOUNDARY
    assert outside.psgc_code is None


def test_polygon_validation_keeps_matching_barangay(tmp_path):
    _write_mulanay_polygons(tmp_path)
    geography = spatial.GeographyIndex(MULANAY_UNITS)
    index = spatial.BoundaryIndex(spatial.load_barangay_polygons(tmp_path, "0405628000"), geography)
    decision = spatial.polygon_validation_decision("0405628013", index, geography, 0.5, 0.5)
    assert decision.outcome == spatial.SAME
