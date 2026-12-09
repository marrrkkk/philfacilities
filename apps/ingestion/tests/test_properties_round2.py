"""Round-2 property invariants mined from the remaining fix commits.

9030c9a (projection dump includes the history schema), c3fc1df (duplicate
aggregation only on independent identity evidence), 8c0fd86 (co-located
cross-type pairs never auto-merge), plus row-5 pins in ``docs/invariants.md``.
Schema-absence pins for rows 7/8/23 live in ``tests/test_api_schema_invariants.py``
(ingestion tests may not import the API package). No database is required;
every helper here is pure or compiles SQL without executing it.
"""

from __future__ import annotations

import importlib.util
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from hypothesis import given, seed, settings
from hypothesis import strategies as st
from philfacilities_core.db.base import Base
from philfacilities_ingest.contracts import LocationData
from philfacilities_ingest.domain.curated import CuratedError, _normalize_location
from philfacilities_ingest.pipeline.aggregation import (
    _auto_pair,
    _cliques,
    _Pair,
    _Ref,
    _strong_pair,
)

SEED = 20261210
prop = settings(max_examples=200, deadline=None)
_ROOT = Path(__file__).resolve().parents[3]


def _load_projection_build():
    import sys

    spec = importlib.util.spec_from_file_location(
        "build_public_projection_round2", _ROOT / "scripts" / "build_public_projection.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up by name
    spec.loader.exec_module(module)
    return module


# 9030c9a: the dump must include every migration schema, not just `history`.


def _model_schemas() -> set[str]:
    import philfacilities_core.db.models  # noqa: F401 - registers every table

    return {table.schema for table in Base.metadata.tables.values() if table.schema}


def test_dump_command_covers_exactly_the_model_schemas() -> None:
    build = _load_projection_build()
    command = build._dump_command("scratch_test")
    dumped = {command[i + 1] for i, value in enumerate(command) if value == "--schema"}
    assert dumped == _model_schemas()
    assert "history" in dumped


# c3fc1df / 8c0fd86: aggregation eligibility needs independent evidence.


def _ref(facility_id: uuid.UUID) -> _Ref:
    facility = SimpleNamespace(
        id=facility_id,
        display_name="Synthetic Example Hospital",
        facility_type="health_facility",
        created_at=datetime.now(UTC),
    )
    location = SimpleNamespace(
        latitude=14.6,
        longitude=121.0,
        precision="source_gps",
        method="source_gps",
        address_text="1 Example Road",
        psgc_code=None,
    )
    return _Ref(facility=facility, location=location, specific=True)


def _pair(
    *,
    name_score: float = 1.0,
    location_score: float = 0.6,
    shared_ids: bool = False,
    auto_eligible: bool = True,
    cross_type: bool = False,
) -> _Pair:
    return _Pair(
        left=_ref(uuid.UUID(int=1)),
        right=_ref(uuid.UUID(int=2)),
        name_score=name_score,
        name_reason="exact",
        location_score=location_score,
        location_reason="same_city",
        distance_m=None,
        shared_address_tokens=0,
        same_city=True,
        same_barangay=False,
        conflicting_location=False,
        conflicting_ids=False,
        shared_ids=shared_ids,
        different_agency=True,
        auto_eligible=auto_eligible,
        note="",
        cross_type=cross_type,
    )


@seed(SEED)
@prop
@given(
    st.floats(min_value=0.9, max_value=1.0, allow_nan=False, allow_infinity=False),
    st.floats(min_value=0.0, max_value=0.899, allow_nan=False, allow_infinity=False),
)
def test_strong_pair_never_rests_on_name_and_city_alone(name_score, location_score) -> None:
    # c3fc1df: exact name + same city, with no shared official ID, no strong
    # location score and no locality bridge, is never a strong pair.
    assert _strong_pair(_pair(name_score=name_score, location_score=location_score)) is False


@seed(SEED)
@prop
@given(st.booleans(), st.booleans(), st.floats(min_value=0.0, max_value=1.0))
def test_strong_pair_iff_independent_evidence_present(shared_ids, locality_bridge, location_score):
    pair = _pair(shared_ids=shared_ids, location_score=location_score)
    pair.locality_bridge = locality_bridge
    assert _strong_pair(pair) == (shared_ids or location_score >= 0.9 or locality_bridge)


@seed(SEED)
@prop
@given(st.booleans(), st.booleans())
def test_auto_pair_is_never_true_for_cross_type_pairs(auto_eligible, cross_type) -> None:
    # 8c0fd86: a co-located cross-type pair may be proposed for review, but
    # _auto_pair must refuse it even when the pair record claims eligibility.
    assert _auto_pair(_pair(auto_eligible=auto_eligible, cross_type=cross_type)) == (
        auto_eligible and not cross_type
    )


def test_cliques_merge_only_strong_same_type_pairs() -> None:
    assert _cliques([_pair()]) == []  # name-only: no strong bridge, no merge
    assert _cliques([_pair(shared_ids=True, cross_type=True)]) == []  # never auto
    strong = _pair(shared_ids=True)
    cliques = _cliques([strong])
    assert len(cliques) == 1
    assert {ref.id for ref in cliques[0]} == {strong.left.id, strong.right.id}


# Row 5: precision+method with a point. Curated path enforces both; the
# canonical LocationData contract enforces method + both-coords (below).


@pytest.mark.parametrize(
    "value",
    [
        {"latitude": "14.6", "longitude": "121.0"},
        {"latitude": "14.6", "longitude": "121.0", "precision": "source_gps"},
        {"latitude": "14.6", "longitude": "121.0", "method": "source_gps"},
        {"precision": "source_gps"},
    ],
)
def test_curated_location_requires_precision_and_method_with_coordinates(value) -> None:
    with pytest.raises(CuratedError):
        _normalize_location(value, field="proposed_value")


def test_curated_location_accepts_point_with_precision_and_method() -> None:
    normalized = _normalize_location(
        {
            "latitude": "14.6",
            "longitude": "121.0",
            "precision": "source_gps",
            "method": "source_gps",
        },
        field="proposed_value",
    )
    assert normalized["precision"] == "source_gps"
    assert normalized["method"] == "source_gps"


def test_location_contract_requires_method_with_point() -> None:
    """Invariant 5 enforcement (see docs/invariants.md row 5).

    A coordinate-bearing LocationData must carry a method, and coordinates
    are both-or-neither — mirroring the curated-input rule. The DB column
    stays nullable for historical rows; the contract is the gate.
    """
    import pytest

    with pytest.raises(ValueError, match="method"):
        LocationData(latitude=14.6, longitude=121.0, precision="source_gps")
    with pytest.raises(ValueError, match="both"):
        LocationData(latitude=14.6, method="source_gps")
    point = LocationData(
        latitude=14.6, longitude=121.0, precision="source_gps", method="source_gps"
    )
    assert point.method == "source_gps"
    assert LocationData().method is None  # No point: method may stay missing.
