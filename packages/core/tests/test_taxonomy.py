"""Vocabulary invariants for the shared taxonomy."""

from __future__ import annotations

from philfacilities_core.domain.taxonomy import (
    DISCOVERY_CANDIDATE,
    FACILITY_KINDS,
    GOVERNMENT_FACILITY,
    INCLUSION_CLASS_LABELS,
    INCLUSION_CLASSES,
    OWNERSHIP_VALUES,
    PRIVATE_PUBLIC_SERVICE_PROVIDER,
    PUBLIC_ACCESS_VENUE,
    PUBLIC_INCLUSION_CLASSES,
)


def test_public_inclusion_classes_are_labelled_and_exclude_discovery() -> None:
    assert PUBLIC_ACCESS_VENUE in PUBLIC_INCLUSION_CLASSES
    assert DISCOVERY_CANDIDATE not in PUBLIC_INCLUSION_CLASSES
    assert set(INCLUSION_CLASSES) == set(PUBLIC_INCLUSION_CLASSES) | {DISCOVERY_CANDIDATE}
    assert set(INCLUSION_CLASSES) == set(INCLUSION_CLASS_LABELS)
    assert all(INCLUSION_CLASS_LABELS[value].strip() for value in INCLUSION_CLASSES)


def test_ownership_and_kind_vocabularies_are_stable() -> None:
    assert OWNERSHIP_VALUES == ("government", "private", "unknown")
    assert GOVERNMENT_FACILITY in PUBLIC_INCLUSION_CLASSES
    assert PRIVATE_PUBLIC_SERVICE_PROVIDER in PUBLIC_INCLUSION_CLASSES
    assert "facility" in FACILITY_KINDS
