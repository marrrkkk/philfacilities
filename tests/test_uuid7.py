"""Unit tests for the monotonic UUIDv7 primary-key generator."""

from __future__ import annotations

import uuid

from philfacilities_core.domain.uuid7 import uuid7


def test_uuid7_shape_is_rfc9562() -> None:
    value = uuid7()
    assert isinstance(value, uuid.UUID)
    assert value.version == 7
    assert value.variant == uuid.RFC_4122
    # The 48 high bits carry the Unix millisecond timestamp.
    assert (value.int >> 80) > 1_700_000_000_000


def test_uuid7_is_monotonic_and_unique() -> None:
    values = [uuid7() for _ in range(5000)]
    assert len(set(values)) == len(values)
    assert values == sorted(values)
