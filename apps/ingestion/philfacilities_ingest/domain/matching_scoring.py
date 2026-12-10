"""Scoring and key helpers for cross-source identity matching.

Extracted from ``matching``: the match-method/status constants,
``GENERIC_FACILITY_NAMES``, ``MatchingError``, and the pure helpers
``candidate_key``, ``_decimal``, ``_distance_m``, ``_facility_snapshot``,
``_subtypes_compatible``, ``_confidence``, ``_geo_confidence``,
``_is_official_dataset``, and ``_name_is_specific``. ``matching`` re-exports
every name here so existing imports keep working unchanged, with object
identity preserved. This is a leaf module: it depends only on ``identity``
helpers, so dependents stay acyclic.
"""

from __future__ import annotations

import hashlib
import math
import uuid
from decimal import Decimal
from typing import Any

from philfacilities_core.db.models import (
    Facility,
    FacilityLocation,
)

from philfacilities_ingest.domain.identity import (
    normalize_name,
    subtypes_compatible,
)

MATCH_METHOD = "exact_normalized_name_psgc_type"


GEO_MATCH_METHOD = "exact_normalized_name_geo"


DEPED_PREFIXED_MATCH_METHOD = "deped_prefixed_school_id"


ALGORITHM_VERSION = "1"


PENDING = "pending"


ACCEPTED = "accepted"


REJECTED = "rejected"


MERGED = "merged"


# Names that are too generic to identify one real-world facility even when two
# points are metres apart. They stay out of the automatic geo queue.
GENERIC_FACILITY_NAMES = frozenset(
    {
        "barangay health station",
        "health center",
        "health centre",
        "rural health unit",
        "birthing center",
        "birthing home",
        "public market",
        "barangay hall",
        "day care center",
        "daycare center",
        "elementary school",
        "high school",
        "national high school",
        "public school",
        "police station",
        "fire station",
        "post office",
        "multi purpose hall",
        "covered court",
        "gymnasium",
        "plaza",
        "terminal",
        "port",
        "airport",
        "hospital",
        "clinic",
    }
)


class MatchingError(Exception):
    """Raised when a review action cannot be applied safely."""


def candidate_key(
    source_record_id: uuid.UUID,
    candidate_facility_id: uuid.UUID,
    *,
    method: str = MATCH_METHOD,
    algorithm_version: str = ALGORITHM_VERSION,
) -> str:
    raw = "|".join(
        (
            method,
            algorithm_version,
            str(source_record_id),
            str(candidate_facility_id),
        )
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _decimal(value: Any) -> float | None:
    return None if value is None else float(value)


def _distance_m(
    source: FacilityLocation | None, candidate: FacilityLocation | None
) -> float | None:
    if source is None or candidate is None:
        return None
    lat1, lon1 = _decimal(source.latitude), _decimal(source.longitude)
    lat2, lon2 = _decimal(candidate.latitude), _decimal(candidate.longitude)
    if None in (lat1, lon1, lat2, lon2):
        return None
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    value = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(value))


def _facility_snapshot(facility: Facility) -> dict[str, Any]:
    return {
        "id": str(facility.id),
        "slug": facility.slug,
        "display_name": facility.display_name,
        "official_name": facility.official_name,
        "facility_type": facility.facility_type,
        "facility_subtype": facility.facility_subtype,
        "ownership": facility.ownership,
        "record_status": facility.record_status,
        "publication_status": facility.publication_status,
        "is_synthetic": facility.is_synthetic,
    }


def _subtypes_compatible(source: Facility, candidate: Facility) -> bool:
    return subtypes_compatible(
        source.facility_type,
        source.facility_subtype,
        candidate.facility_subtype,
    )


def _confidence(
    source_location: FacilityLocation | None,
    candidate_location: FacilityLocation | None,
) -> tuple[Decimal, float | None, bool]:
    confidence = 0.800
    distance = _distance_m(source_location, candidate_location)
    address_match = bool(
        source_location
        and candidate_location
        and source_location.address_text
        and candidate_location.address_text
        and normalize_name(source_location.address_text)
        == normalize_name(candidate_location.address_text)
    )
    if address_match:
        confidence += 0.100
    if distance is not None and distance <= 250:
        confidence += 0.050
    return Decimal(str(min(confidence, 0.950))).quantize(Decimal("0.001")), distance, address_match


def _is_official_dataset(dataset_slugs: set[str]) -> bool:
    return any(
        not slug.startswith("osm-") and not slug.startswith("bettergov") for slug in dataset_slugs
    )


def _name_is_specific(display_name: str) -> bool:
    normalized = normalize_name(display_name)
    return (
        len(normalized) >= 12
        and len(normalized.split()) >= 2
        and normalized not in GENERIC_FACILITY_NAMES
    )


def _geo_confidence(
    distance_m: float,
    *,
    official_side: bool,
) -> Decimal:
    if distance_m <= 10:
        value = 0.950
    elif distance_m <= 25:
        value = 0.930
    elif distance_m <= 50:
        value = 0.900
    else:
        value = 0.800
    if not official_side:
        value = min(value, 0.850)
    return Decimal(str(value)).quantize(Decimal("0.001"))
