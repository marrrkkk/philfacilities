"""Identity and location evidence scoring for facility aggregation.

Extracted from ``aggregation``: the ``_Ref``/``_Pair`` snapshots, the
auto-merge score constants, official-identifier and location evidence
(``_id_evidence``, ``_location_evidence``, ``_conflicting_location``), and
``_evaluate_pair`` with its official/map locality bridge. ``aggregation``
re-exports every name here so existing imports from that module keep
working unchanged. This module depends on ``aggregation_admin`` for
city/barangay alias resolution.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from philfacilities_core.db.models import (
    Facility,
    FacilityLocation,
)
from philfacilities_core.domain.taxonomy import (
    LOCATION_PRECISION_BARANGAY_CENTROID,
    LOCATION_PRECISION_MAP_GEOCODED,
)

from philfacilities_ingest.domain.identity import (
    address_overlap,
    address_tokens,
    name_similarity,
    normalize_name,
)
from philfacilities_ingest.domain.matching import (
    _distance_m,
    _subtypes_compatible,
)
from philfacilities_ingest.pipeline.aggregation_admin import (
    _AdminIndex,
    _city_aliases,
    _mentions_admin_name,
)

AUTO_MIN_NAME_SCORE = 0.9
AUTO_MIN_LOCATION_SCORE = 0.9


# Two rows from the same agency with the exact same name are duplicates only
# when they describe the same point, not merely the same city or barangay.
# A source can legitimately publish several branches of one office in a city.
SAME_AGENCY_POINT_DISTANCE_M = 50.0


# Map features are bbox centres, not surveyed points. One institution is often
# mapped as both a campus/building polygon and a gate or entrance with the same
# name a few dozen metres away. When both points are map-derived and agree on
# the barangay, allow a wider point match; surveyed points keep the tight rule.
SAME_AGENCY_MAP_POINT_DISTANCE_M = 100.0


MAP_DERIVED_PRECISIONS = frozenset(
    {LOCATION_PRECISION_MAP_GEOCODED, LOCATION_PRECISION_BARANGAY_CENTROID}
)


# Only the OSM education layer has the observed gate/building duplication: a
# named institution mapped as both an amenity polygon and an entrance/building.
# Other community layers contain distinct branches a few dozen metres apart,
# so they keep the tight rule and any wider match stays a review candidate.
OSM_EDUCATION_DATASET = "osm-education-facilities"


INSTITUTION_MAP_AMENITIES = frozenset(
    {"school", "university", "college", "kindergarten", "preschool"}
)


CITY_ONLY_LOCATION_SCORE = 0.6


CONFLICTING_POINT_DISTANCE_M = 1_000.0


@dataclass
class _Ref:
    facility: Facility
    location: FacilityLocation
    agency_codes: set[str] = field(default_factory=set)
    dataset_slugs: set[str] = field(default_factory=set)
    official: bool = False
    # (source_record_id, agency_code, dataset_slug, authority_level) — plain
    # values keep the whole-registry scan from loading every source record,
    # release and dataset as ORM instances.
    links: list[tuple[uuid.UUID, str, str, str]] = field(default_factory=list)
    name_key: str = ""
    token_key: str = ""
    specific: bool = False
    generic: bool = False
    city_code: str | None = None
    barangay_code: str | None = None
    city_name: str | None = None
    barangay_name: str | None = None
    # True when the code was resolved from the source's municipality/barangay
    # text rather than supplied as a PSGC code. Matching evidence records this
    # distinction; it is never written back as a published location code.
    city_code_derived: bool = False
    barangay_code_derived: bool = False
    deped_ids: set[str] = field(default_factory=set)
    doh_ids: set[str] = field(default_factory=set)
    doe_ids: set[str] = field(default_factory=set)
    # True when an OSM education source row carries an institution amenity tag.
    institution_map_feature: bool = False
    # Every published address claim for the facility. The current location's
    # address_text can be a short subset of what a source actually supplied.
    address_claims: list[str] = field(default_factory=list)

    @property
    def id(self) -> uuid.UUID:
        return self.facility.id


@dataclass
class _Pair:
    left: _Ref
    right: _Ref
    name_score: float
    name_reason: str
    location_score: float
    location_reason: str
    distance_m: float | None
    shared_address_tokens: int
    same_city: bool
    same_barangay: bool
    conflicting_location: bool
    conflicting_ids: bool
    shared_ids: bool
    different_agency: bool
    auto_eligible: bool
    note: str
    cross_type: bool = False
    # An address-only official row was bridged to a mapped row by locality
    # evidence rather than a point, barangay, address token or shared ID.
    locality_bridge: bool = False


def _different_agencies(left: _Ref, right: _Ref) -> bool:
    if not left.agency_codes or not right.agency_codes:
        return False
    if left.agency_codes != right.agency_codes:
        return True
    return len(left.agency_codes) > 1


def _same_agency_duplicate(
    left: _Ref,
    right: _Ref,
    *,
    name_score: float,
    distance: float | None,
    conflicting_ids: bool,
    conflicting_location: bool,
    distance_limit: float = SAME_AGENCY_POINT_DISTANCE_M,
) -> bool:
    """Whether two rows from one agency are the same point, not two branches.

    This is deliberately stricter than a cross-agency match. The name must be
    identical, both records must be specific named places, and the rows must
    share a point within ``distance_limit``. The same city, barangay or
    free-text address alone is not enough, because one agency can publish
    several branches of the same office in one barangay and often repeats a
    city-level address for them. Callers may widen the limit only for
    map-derived points that independently agree on the barangay.
    """

    if name_score != 1.0 or conflicting_ids or conflicting_location:
        return False
    if not left.agency_codes or left.agency_codes != right.agency_codes:
        return False
    if not left.specific or not right.specific or left.generic or right.generic:
        return False
    return distance is not None and distance <= distance_limit


def _id_evidence(left: _Ref, right: _Ref) -> tuple[bool, bool]:
    """Return ``(conflict, shared)`` for official identifiers."""

    for field_name in ("deped_ids", "doh_ids", "doe_ids"):
        left_ids = getattr(left, field_name)
        right_ids = getattr(right, field_name)
        if left_ids and right_ids:
            if left_ids & right_ids:
                return False, True
            return True, False
    return False, False


def _location_evidence(
    left: _Ref,
    right: _Ref,
    admin: _AdminIndex,
) -> tuple[float, str, float | None, int, bool, bool]:
    same_city = bool(left.city_code and right.city_code and left.city_code == right.city_code)
    same_barangay = bool(
        left.barangay_code and right.barangay_code and left.barangay_code == right.barangay_code
    )
    mentions_barangay = bool(
        (
            left.barangay_name
            and _mentions_admin_name(right.location.address_text, left.barangay_name)
        )
        or (
            right.barangay_name
            and _mentions_admin_name(left.location.address_text, right.barangay_name)
        )
    )
    shared_address = address_overlap(
        left.location.address_text,
        right.location.address_text,
        administrative_names=admin.administrative_tokens,
    )
    distance = _distance_m(left.location, right.location)
    if same_barangay or mentions_barangay:
        return 1.0, "same_barangay", distance, shared_address, same_city, same_barangay
    if distance is not None and distance <= 50:
        return 1.0, "coordinates_within_50m", distance, shared_address, same_city, same_barangay
    if distance is not None and distance <= 250 and same_city:
        return 0.9, "coordinates_within_250m", distance, shared_address, same_city, same_barangay
    if shared_address >= 1 and same_city:
        return 0.9, "shared_address", distance, shared_address, same_city, same_barangay
    if same_city:
        return (
            CITY_ONLY_LOCATION_SCORE,
            "same_city",
            distance,
            shared_address,
            same_city,
            same_barangay,
        )
    if distance is not None and distance <= 250:
        return (
            0.7,
            "coordinates_within_250m_no_city",
            distance,
            shared_address,
            same_city,
            same_barangay,
        )
    return 0.0, "no_location_evidence", distance, shared_address, same_city, same_barangay


_STREET_ADDRESS_MARKERS = frozenset(
    {
        "ave",
        "avenue",
        "blvd",
        "boulevard",
        "dr",
        "drive",
        "highway",
        "hwy",
        "lane",
        "purok",
        "rd",
        "road",
        "sitio",
        "st",
        "street",
        "subd",
        "subdivision",
    }
)


_ADMIN_ADDRESS_WORDS = frozenset(
    {
        "barangay",
        "bgy",
        "brgy",
        "capital",
        "city",
        "district",
        "first",
        "fourth",
        "huc",
        "municipality",
        "ncr",
        "not",
        "pob",
        "poblacion",
        "province",
        "region",
        "second",
        "sixth",
        "third",
        "zone",
    }
)


def _street_address_tokens(
    value: str | None,
    administrative_names: set[str] | frozenset[str] | None = None,
) -> set[str]:
    """Return address tokens that can distinguish one street address from another.

    City, barangay and region names are administrative context, not street
    evidence. Numeric tokens are usually house or barangay numbers and cannot
    distinguish two nearby descriptions of the same block.
    """

    return {
        token
        for token in address_tokens(value, administrative_names=administrative_names)
        if not token.isdigit() and token not in _ADMIN_ADDRESS_WORDS
    }


def _has_street_marker(value: str | None) -> bool:
    """Whether an address names a street-level location rather than a locality."""

    return bool(set(normalize_name(value).split()) & _STREET_ADDRESS_MARKERS)


def _conflicting_location(
    left: _Ref,
    right: _Ref,
    distance: float | None,
    *,
    same_barangay: bool,
    name_score: float,
    administrative_names: set[str] | frozenset[str] | None = None,
) -> bool:
    if distance is not None and distance > CONFLICTING_POINT_DISTANCE_M:
        return True
    if same_barangay:
        # DepEd commonly publishes a site note ("Purok 2") while OSM publishes
        # the barangay name. Once both records agree on the same barangay, that
        # administrative bridge outranks a difference in free-text address.
        return False
    if left.barangay_code and right.barangay_code and left.barangay_code != right.barangay_code:
        # A crowd-sourced or geocoded point can fall on the neighbouring side of
        # a barangay boundary while an official registry places the same site in
        # its own barangay. When the names are exact, both places are specific,
        # the points are within 50 m, and at least one side is map-derived, the
        # mismatch is boundary noise rather than evidence of two facilities.
        if (
            name_score == 1.0
            and distance is not None
            and distance <= 50
            and left.specific
            and right.specific
            and not left.generic
            and not right.generic
        ):
            return not _has_map_derived_precision(left, right)
        return True
    left_tokens = _street_address_tokens(
        left.location.address_text,
        administrative_names=administrative_names,
    )
    right_tokens = _street_address_tokens(
        right.location.address_text,
        administrative_names=administrative_names,
    )
    # Distinct street-level addresses are evidence of different branches. Only
    # treat them as a conflict when both sides actually carry street evidence
    # and no address token matches at all. A locality-only description (for
    # example "Lucena City, Quezon") is less precise than a street address, not
    # a competing one.
    if not (left_tokens and right_tokens and not (left_tokens & right_tokens)):
        return False
    if not (
        _has_street_marker(left.location.address_text)
        and _has_street_marker(right.location.address_text)
    ):
        return False
    # A specific matching name at the same point outranks a free-text address
    # difference. One source often records a street while the other records an
    # administrative or compound description of the same site.
    same_specific_name_at_same_point = (
        distance is not None
        and distance <= 50
        and name_score >= AUTO_MIN_NAME_SCORE
        and left.specific
        and right.specific
        and not left.generic
        and not right.generic
    )
    return not same_specific_name_at_same_point


# Precision classes for the barangay-boundary exception. A map-derived point
# cannot establish which side of a barangay boundary a site is on; two
# independently surveyed points that disagree stay separate.
_LOCATION_PRECISIONS = (
    frozenset({"source_gps", "gps_verified", "surveyed", "field_verified"}) | MAP_DERIVED_PRECISIONS
)


def _has_map_derived_precision(left: _Ref, right: _Ref) -> bool:
    left_map = left.location.precision in MAP_DERIVED_PRECISIONS
    right_map = right.location.precision in MAP_DERIVED_PRECISIONS
    if not (left_map or right_map):
        return False
    other = right if left_map else left
    return other.location.precision in _LOCATION_PRECISIONS


def _evaluate_pair(
    left: _Ref,
    right: _Ref,
    admin: _AdminIndex,
    *,
    allow_type_mismatch: bool = False,
) -> _Pair | None:
    same_type = left.facility.facility_type == right.facility.facility_type
    if not same_type and not allow_type_mismatch:
        return None
    if same_type and not _subtypes_compatible(left.facility, right.facility):
        return None
    name_score, name_reason = name_similarity(
        left.facility.display_name,
        right.facility.display_name,
        school="school" in (left.facility.facility_type, right.facility.facility_type),
    )
    if name_score < AUTO_MIN_NAME_SCORE:
        return None
    (
        location_score,
        location_reason,
        distance,
        shared_address,
        same_city,
        same_barangay,
    ) = _location_evidence(left, right, admin)
    conflicting_location = _conflicting_location(
        left,
        right,
        distance,
        same_barangay=same_barangay,
        name_score=name_score,
        administrative_names=admin.administrative_tokens,
    )
    conflicting_ids, shared_ids = _id_evidence(left, right)
    different_agency = _different_agencies(left, right)
    cross_type = not same_type
    if cross_type:
        # A type disagreement is evidence in its own right. Co-location and a
        # matching specific name are enough to ask a reviewer, never enough to
        # merge automatically.
        auto = False
        note = "facility type differs; review required"
    elif not different_agency:
        map_points_agree = (
            same_barangay
            and OSM_EDUCATION_DATASET in left.dataset_slugs
            and OSM_EDUCATION_DATASET in right.dataset_slugs
            and (left.institution_map_feature or right.institution_map_feature)
            and left.location.precision in MAP_DERIVED_PRECISIONS
            and right.location.precision in MAP_DERIVED_PRECISIONS
        )
        auto = _same_agency_duplicate(
            left,
            right,
            name_score=name_score,
            distance=distance,
            conflicting_ids=conflicting_ids,
            conflicting_location=conflicting_location,
            distance_limit=(
                SAME_AGENCY_MAP_POINT_DISTANCE_M
                if map_points_agree
                else SAME_AGENCY_POINT_DISTANCE_M
            ),
        )
        note = (
            "same-agency exact map duplicate"
            if auto and map_points_agree
            else "same-agency exact duplicate"
            if auto
            else "same agency only"
        )
    elif conflicting_ids:
        auto = False
        note = "conflicting official identifiers"
    elif conflicting_location:
        auto = False
        note = "address or coordinates point to different places"
    elif not left.specific or not right.specific or left.generic or right.generic:
        auto = location_score >= AUTO_MIN_LOCATION_SCORE
        note = "generic name requires strong location evidence"
    elif name_score == 1.0:
        if same_city and (left.official or right.official):
            auto = True
            note = "exact canonical name and same city with an official source"
        else:
            auto = location_score >= AUTO_MIN_LOCATION_SCORE
            note = "exact canonical name with strong location evidence"
    else:
        auto = location_score >= AUTO_MIN_LOCATION_SCORE
        note = "name variant requires strong location evidence"
    pair = _Pair(
        left=left,
        right=right,
        name_score=name_score,
        name_reason=name_reason,
        location_score=location_score,
        location_reason=location_reason,
        distance_m=distance,
        shared_address_tokens=shared_address,
        same_city=same_city,
        same_barangay=same_barangay,
        conflicting_location=conflicting_location,
        conflicting_ids=conflicting_ids,
        shared_ids=shared_ids,
        different_agency=different_agency,
        auto_eligible=auto,
        note=note,
        cross_type=cross_type,
    )
    pair.locality_bridge = _official_map_locality_bridge(pair)
    return pair


def _official_map_locality_bridge(pair: _Pair) -> bool:
    """Whether an address-only official row and a mapped row name one place.

    A registry can publish an exact, specific name and a street/locality address
    with no point, while OpenStreetMap publishes the same name with a bbox
    centre. City-level name agreement is normally too weak, but an official
    address that independently names the mapped city (or shares a street token)
    is a second identity dimension: it is not a name match alone.
    """

    if pair.different_agency is False or pair.conflicting_ids or pair.conflicting_location:
        return False
    if pair.name_score != 1.0 or not pair.same_city:
        return False
    if not pair.left.specific or not pair.right.specific or pair.left.generic or pair.right.generic:
        return False
    if pair.distance_m is not None and pair.distance_m > 250:
        return False
    official = pair.left if pair.left.official else pair.right
    community = pair.right if pair.left.official else pair.left
    if official.official == community.official:
        return False
    if community.location.latitude is None:
        return False
    # An official point far from the mapped point is independent contrary
    # evidence; only an address-only official claim can use this bridge.
    if official.location.latitude is not None and (
        pair.distance_m is None or pair.distance_m > 250
    ):
        return False
    if pair.shared_address_tokens >= 1:
        return True
    official_addresses = list(official.address_claims)
    if official.location.address_text:
        official_addresses.append(official.location.address_text)
    community_addresses = list(community.address_claims)
    if community.location.address_text:
        community_addresses.append(community.location.address_text)
    administrative_names = frozenset(_city_aliases(community.city_name or ""))
    official_tokens: set[str] = set()
    for address in official_addresses:
        official_tokens |= _street_address_tokens(address, administrative_names)
        if community.city_name and any(
            _mentions_admin_name(address, alias) for alias in _city_aliases(community.city_name)
        ):
            return True
    community_tokens: set[str] = set()
    for address in community_addresses:
        community_tokens |= _street_address_tokens(address, administrative_names)
    if official_tokens & community_tokens:
        return True
    return bool(
        official.barangay_code
        and community.barangay_code
        and official.barangay_code == community.barangay_code
    )
