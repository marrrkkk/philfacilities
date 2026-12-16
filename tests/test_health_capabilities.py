"""ADR 0017 capability vocabulary: audited detail-derived codes only."""

from __future__ import annotations

from philfacilities_core.domain import taxonomy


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
