"""Property-based invariants mined from past bug fixes and the data rules.

Each property states a rule that example tests only sampled: PSGC leading
zeros are significant (``test_parsers.py``), a missing coordinate is never
coerced to ``0.0``, name normalization is a pure fold, candidate keys are
deterministic, geo confidence cannot rise with distance, and all-caps display
names are title-cased without flattening abbreviations (9435aa8). See
``docs/invariants.md`` for the register these properties feed.
"""

from __future__ import annotations

import math
import re
import string
import uuid
from decimal import Decimal
from types import SimpleNamespace

from hypothesis import assume, given, seed, settings
from hypothesis import strategies as st
from philfacilities_ingest.domain.identity import (
    _CONVENTIONAL_ABBREVIATIONS,
    _NAME_CONNECTORS,
    _PREFERRED_FORMS,
    _UPPERCASE_NAME_TOKENS,
    normalize_display_name,
    normalize_name,
    psgc_barangay_code,
    psgc_city_code,
)
from philfacilities_ingest.domain.location_fill import _coordinate
from philfacilities_ingest.domain.matching import _distance_m, _geo_confidence, candidate_key
from philfacilities_ingest.domain.validators import PHILIPPINES_BBOX, coordinate_issue
from philfacilities_ingest.sources.common import (
    bounded_float,
    normalise_code,
    parse_float,
    parse_int,
)

SEED = 20261210
prop = settings(max_examples=200, deadline=None)

_uuids = st.builds(uuid.UUID, int=st.integers(min_value=0, max_value=2**128 - 1))
_latitudes = st.floats(min_value=-90, max_value=90, allow_nan=False, allow_infinity=False)
_longitudes = st.floats(min_value=-180, max_value=180, allow_nan=False, allow_infinity=False)
_digit_strings = st.text(alphabet="0123456789", min_size=1, max_size=12)
_ten_digit_strings = st.text(alphabet="0123456789", min_size=10, max_size=10)


def _point(latitude, longitude):
    return SimpleNamespace(latitude=latitude, longitude=longitude)


# 1. PSGC/code normalization preserves leading zeros (invariant 4).


@seed(SEED)
@prop
@given(_digit_strings)
def test_normalise_code_preserves_leading_zeros(code: str) -> None:
    assert normalise_code(code) == code


@seed(SEED)
@prop
@given(_digit_strings)
def test_normalise_code_strips_spreadsheet_decimal_suffix_only(code: str) -> None:
    assert normalise_code(f"  {code}.0 ") == code


@seed(SEED)
@prop
@given(st.one_of(st.none(), st.text(alphabet=" \t\n", min_size=0, max_size=8)))
def test_normalise_code_missing_stays_missing(value) -> None:
    assert normalise_code(value) is None


@seed(SEED)
@prop
@given(st.one_of(st.none(), st.text(max_size=30)))
def test_normalise_code_is_idempotent(value) -> None:
    assert normalise_code(normalise_code(value)) == normalise_code(value)


@seed(SEED)
@prop
@given(_ten_digit_strings)
def test_psgc_city_code_preserves_leading_zeros(code: str) -> None:
    assume(code[4:7] != "000")
    assert psgc_city_code(code) == code[:7]


@seed(SEED)
@prop
@given(_ten_digit_strings)
def test_psgc_barangay_code_preserves_leading_zeros(code: str) -> None:
    assume(not code.endswith("000"))
    assert psgc_barangay_code(code) == code


# 2. Missing stays missing: never coerced to 0.0 (invariant 3).


@seed(SEED)
@prop
@given(_latitudes, _longitudes)
def test_coordinate_issue_treats_any_missing_coordinate_as_missing(
    latitude: float, longitude: float
) -> None:
    assert coordinate_issue(None, longitude) is None
    assert coordinate_issue(latitude, None) is None
    assert coordinate_issue(None, None) is None


@seed(SEED)
@prop
@given(
    st.floats(
        min_value=PHILIPPINES_BBOX["min_lat"],
        max_value=PHILIPPINES_BBOX["max_lat"],
        allow_nan=False,
        allow_infinity=False,
    ),
    st.floats(
        min_value=PHILIPPINES_BBOX["min_lon"],
        max_value=PHILIPPINES_BBOX["max_lon"],
        allow_nan=False,
        allow_infinity=False,
    ),
)
def test_coordinate_issue_accepts_points_inside_plausibility_box(
    latitude: float, longitude: float
) -> None:
    assert coordinate_issue(latitude, longitude) is None


@seed(SEED)
@prop
@given(
    st.one_of(
        st.floats(
            min_value=-90,
            max_value=PHILIPPINES_BBOX["min_lat"] - 0.001,
            allow_nan=False,
            allow_infinity=False,
        ),
        st.floats(
            min_value=PHILIPPINES_BBOX["max_lat"] + 0.001,
            max_value=90,
            allow_nan=False,
            allow_infinity=False,
        ),
    ),
    st.one_of(
        st.floats(
            min_value=-180,
            max_value=PHILIPPINES_BBOX["min_lon"] - 0.001,
            allow_nan=False,
            allow_infinity=False,
        ),
        st.floats(
            min_value=PHILIPPINES_BBOX["max_lon"] + 0.001,
            max_value=180,
            allow_nan=False,
            allow_infinity=False,
        ),
    ),
)
def test_coordinate_issue_retains_implausible_point_verbatim(
    latitude: float, longitude: float
) -> None:
    issue = coordinate_issue(latitude, longitude)
    assert issue is not None
    assert issue["details"] == {"latitude": latitude, "longitude": longitude}


@seed(SEED)
@prop
@given(
    st.one_of(
        st.none(),
        st.floats(min_value=-360, max_value=360, allow_nan=False, allow_infinity=False),
        st.text(max_size=12),
    )
)
def test_bounded_float_missing_stays_missing_and_result_is_in_bounds(value) -> None:
    result = bounded_float(value, (4.2, 21.5))
    if value is None:
        assert result is None
    assert result is None or 4.2 <= result <= 21.5


@seed(SEED)
@prop
@given(st.one_of(st.none(), st.text(alphabet=" \t\n", min_size=0, max_size=8)))
def test_parse_numbers_missing_stays_missing(value) -> None:
    assert parse_float(value) is None
    assert parse_int(value) is None


_FILLER_PAYLOAD = st.dictionaries(
    keys=st.sampled_from(["name", "id", "addr_city", "tags"]),
    values=st.one_of(st.none(), st.text(max_size=10), _latitudes),
    max_size=5,
)


@seed(SEED)
@prop
@given(_FILLER_PAYLOAD)
def test_osm_coordinate_without_coordinate_keys_stays_missing(payload: dict) -> None:
    assert _coordinate(payload) == (None, None)


@seed(SEED)
@prop
@given(_FILLER_PAYLOAD, _latitudes)
def test_osm_coordinate_single_sided_pair_stays_missing(payload: dict, latitude: float) -> None:
    assert _coordinate({**payload, "latitude": latitude}) == (None, None)


@seed(SEED)
@prop
@given(
    st.dictionaries(
        keys=st.sampled_from(
            [
                "_bbox_center_latitude",
                "_bbox_center_longitude",
                "latitude",
                "longitude",
                "lat",
                "lon",
                "name",
            ]
        ),
        values=st.one_of(st.none(), _latitudes, st.text(max_size=10)),
        max_size=7,
    )
)
def test_osm_coordinate_is_never_half_filled(payload: dict) -> None:
    latitude, longitude = _coordinate(payload)
    assert (latitude is None) == (longitude is None)


# 3. normalize_name is idempotent.


@seed(SEED)
@prop
@given(st.one_of(st.none(), st.text(max_size=60)))
def test_normalize_name_is_idempotent(value) -> None:
    assert normalize_name(normalize_name(value)) == normalize_name(value)


@seed(SEED)
@prop
@given(st.text(max_size=60))
def test_normalize_name_output_is_folded_tokens(value: str) -> None:
    output = normalize_name(value)
    assert re.fullmatch(r"[a-z0-9 ]*", output)
    assert output == output.strip()
    assert "  " not in output


# 4. candidate_key determinism (matching.py, imported read-only).


@seed(SEED)
@prop
@given(
    _uuids,
    _uuids,
    st.sampled_from(["exact_normalized_name_psgc_type", "exact_normalized_name_geo"]),
    st.sampled_from(["1", "2"]),
)
def test_candidate_key_is_deterministic(source_id, candidate_id, method, version) -> None:
    key = candidate_key(source_id, candidate_id, method=method, algorithm_version=version)
    assert key == candidate_key(source_id, candidate_id, method=method, algorithm_version=version)
    assert re.fullmatch(r"[0-9a-f]{64}", key)


@seed(SEED)
@prop
@given(_uuids, _uuids)
def test_candidate_key_changes_when_source_and_candidate_swap(source_id, candidate_id) -> None:
    assume(source_id != candidate_id)
    assert candidate_key(source_id, candidate_id) != candidate_key(candidate_id, source_id)


# 5. _geo_confidence is non-increasing with distance and capped without an
# official side (matching.py, imported read-only).


@seed(SEED)
@prop
@given(st.floats(min_value=0, max_value=100_000, allow_nan=False, allow_infinity=False))
def test_geo_confidence_never_exceeds_cap_without_official_side(distance: float) -> None:
    assert _geo_confidence(distance, official_side=False) <= Decimal("0.850")


@seed(SEED)
@prop
@given(
    st.floats(min_value=0, max_value=50_000, allow_nan=False, allow_infinity=False),
    st.floats(min_value=0, max_value=50_000, allow_nan=False, allow_infinity=False),
    st.booleans(),
)
def test_geo_confidence_is_nonincreasing_with_distance(
    distance: float, delta: float, official: bool
) -> None:
    nearer = _geo_confidence(distance, official_side=official)
    farther = _geo_confidence(distance + delta, official_side=official)
    assert nearer >= farther
    assert Decimal("0.800") <= farther <= nearer <= Decimal("0.950")


# 6. Display-name title-casing from 9435aa8 (identity.normalize_display_name).


@seed(SEED)
@prop
@given(st.one_of(st.none(), st.text(max_size=50)))
def test_normalize_display_name_leaves_mixed_case_unchanged(value) -> None:
    letters = [character for character in (value or "") if character.isalpha()]
    if not letters or not all(character.isupper() for character in letters):
        assert normalize_display_name(value) == (value or "")


@seed(SEED)
@prop
@given(st.lists(st.sampled_from(string.ascii_uppercase), min_size=1, max_size=5))
def test_normalize_display_name_single_letters_stay_uppercase(letters: list[str]) -> None:
    phrase = " ".join(letters)
    assert normalize_display_name(phrase) == phrase


_SYLLABLE = st.builds(
    lambda consonant, vowel, tail: consonant + vowel + tail,
    st.sampled_from("bcdfghjklmnpqrstvwxyz"),
    st.sampled_from("aeiou"),
    st.sampled_from(["", "b", "d", "g", "l", "m", "n", "r", "s", "t"]),
)
_ORDINARY_WORD = st.builds(
    lambda parts: "".join(parts).upper(),
    st.lists(_SYLLABLE, min_size=2, max_size=3),
)
_ROMAN = re.compile(
    r"(?i)^(?:i|ii|iii|iv|v|vi|vii|viii|ix|x|xi|xii|xiii|xiv|xv|xvi|xvii|xviii|xix|xx)$"
)


@seed(SEED)
@prop
@given(st.lists(_ORDINARY_WORD, min_size=2, max_size=4))
def test_normalize_display_name_all_caps_ordinary_words_are_title_cased(words: list[str]) -> None:
    for word in words:
        assume(word.casefold() not in _UPPERCASE_NAME_TOKENS)
        assume(word.casefold() not in _CONVENTIONAL_ABBREVIATIONS)
        assume(word.casefold() not in _PREFERRED_FORMS)
        assume(word.casefold() not in _NAME_CONNECTORS)
        assume(not _ROMAN.fullmatch(word))
    phrase = " ".join(words)
    output = normalize_display_name(phrase)
    assert output.lower() == phrase.lower()
    assert output != phrase
    assert output.split()[0] == words[0].capitalize()
    letters = [character for character in output if character.isalpha()]
    assert not all(character.isupper() for character in letters)


# 7. Haversine distance symmetry and zero self-distance (matching.py).


@seed(SEED)
@prop
@given(_latitudes, _longitudes, _latitudes, _longitudes)
def test_distance_m_is_symmetric(lat1, lon1, lat2, lon2) -> None:
    forward = _distance_m(_point(lat1, lon1), _point(lat2, lon2))
    backward = _distance_m(_point(lat2, lon2), _point(lat1, lon1))
    assert forward is not None and backward is not None
    assert forward >= 0
    assert math.isclose(forward, backward, rel_tol=1e-12, abs_tol=1e-9)


@seed(SEED)
@prop
@given(_latitudes, _longitudes)
def test_distance_m_self_distance_is_zero(latitude: float, longitude: float) -> None:
    point = _point(latitude, longitude)
    assert _distance_m(point, point) == 0.0


@seed(SEED)
@prop
@given(
    st.one_of(st.none(), _latitudes),
    _longitudes,
    _latitudes,
    _longitudes,
)
def test_distance_m_missing_coordinate_stays_missing(latitude, lon1, lat2, lon2) -> None:
    candidate = _point(latitude, lon1)
    other = _point(lat2, lon2)
    assert (_distance_m(candidate, other) is None) == (latitude is None)
    assert (_distance_m(other, candidate) is None) == (latitude is None)
