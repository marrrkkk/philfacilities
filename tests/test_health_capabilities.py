"""ADR 0017 capability vocabulary: audited detail-derived codes only."""

from __future__ import annotations

from philfacilities_api.api.query import facility_conditions
from philfacilities_core.db.models import Facility
from philfacilities_core.domain import taxonomy
from sqlalchemy import select
from sqlalchemy.dialects import postgresql


def test_capability_condition_is_publication_gated() -> None:
    conditions = facility_conditions(capability="animal_bite_center")
    sql = str(
        select(Facility)
        .where(*conditions)
        .compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    )
    # The detail endpoint only exposes a profile whose source record is
    # rights-cleared; the capability filter must apply the same gate
    # instead of matching any health profile row (review C1).
    assert "health.profiles" in sql
    assert "source.records" in sql


def test_approved_capability_codes_match_adr_0017() -> None:
    assert taxonomy.HEALTH_CAPABILITIES == (
        "animal_bite_center",
        "blood_service",
        "dialysis_center",
        "birthing_home",
    )


def test_every_capability_has_label_and_nonempty_detail_values() -> None:
    for code in taxonomy.HEALTH_CAPABILITIES:
        assert taxonomy.HEALTH_CAPABILITY_LABELS[code]
        values = taxonomy.HEALTH_CAPABILITY_DETAIL_VALUES[code]
        assert values and all(value.strip() for value in values)


def test_animal_bite_values_are_the_exact_nhfr_detail_strings() -> None:
    assert taxonomy.HEALTH_CAPABILITY_DETAIL_VALUES["animal_bite_center"] == (
        "Animal Bite Treatment Center",
        "Animal Bite Center",
    )
    assert taxonomy.HEALTH_CAPABILITY_DETAIL_VALUES["blood_service"] == ("Blood Service Facility",)
