"""Rights and publication vocabulary invariants shared by both apps."""

from __future__ import annotations

from philfacilities_core.domain.rights import (
    ALL_RIGHTS,
    NON_PUBLIC_RIGHTS,
    PUBLIC_RIGHTS,
    RIGHTS_APPROVED_ATTRIBUTION,
    RIGHTS_APPROVED_PUBLIC,
    RIGHTS_RESTRICTED,
    RIGHTS_UNKNOWN,
    dataset_is_publishable,
    gate_is_public,
    normalize_rights,
    rights_allow_public,
)


def test_public_and_non_public_rights_are_disjoint() -> None:
    assert not (PUBLIC_RIGHTS & NON_PUBLIC_RIGHTS)
    assert PUBLIC_RIGHTS | NON_PUBLIC_RIGHTS == ALL_RIGHTS
    assert RIGHTS_APPROVED_PUBLIC in PUBLIC_RIGHTS
    assert RIGHTS_APPROVED_ATTRIBUTION in PUBLIC_RIGHTS
    assert RIGHTS_RESTRICTED in NON_PUBLIC_RIGHTS
    assert RIGHTS_UNKNOWN in NON_PUBLIC_RIGHTS


def test_legacy_values_normalize_to_canonical_states() -> None:
    assert normalize_rights("allowed_with_conditions") == RIGHTS_APPROVED_ATTRIBUTION
    assert normalize_rights("restricted") == RIGHTS_RESTRICTED
    assert normalize_rights(None) == RIGHTS_UNKNOWN
    assert normalize_rights("not_a_right") == RIGHTS_UNKNOWN


def test_public_gate_and_dataset_decisions_are_consistent() -> None:
    assert rights_allow_public(RIGHTS_APPROVED_PUBLIC)
    assert not rights_allow_public(RIGHTS_RESTRICTED)
    assert gate_is_public("published") and not gate_is_public("blocked")
    assert dataset_is_publishable(
        redistribution_status=RIGHTS_APPROVED_PUBLIC,
        gate_status="published",
        is_synthetic=False,
    )
    assert not dataset_is_publishable(
        redistribution_status=RIGHTS_RESTRICTED,
        gate_status="published",
        is_synthetic=False,
    )
    assert dataset_is_publishable(
        redistribution_status=RIGHTS_RESTRICTED,
        gate_status="blocked",
        is_synthetic=True,
    )
