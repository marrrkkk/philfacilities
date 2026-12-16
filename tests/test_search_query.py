"""Pure query-understanding tests; no database or API needed."""

from __future__ import annotations

from philfacilities_api.services.search_query import (
    PlaceMatch,
    build_tsquery,
    detect_source_id,
    normalize_query,
    parse_query,
    tokenize,
)
from philfacilities_core.domain.taxonomy import GOVERNMENT_OFFICE, HEALTH_FACILITY, SCHOOL
from philfacilities_core.domain.text import ACCENT_FROM, ACCENT_TO, fold_accents


def test_portable_accent_translation_is_balanced() -> None:
    assert len(ACCENT_FROM) == len(ACCENT_TO)
    assert "ñ" in ACCENT_FROM and "á" in ACCENT_FROM
    assert fold_accents("Peñafrancia") == "Penafrancia"
    assert normalize_query("Peñafrancia") == "penafrancia"


def test_normalize_folds_case_accents_and_spacing() -> None:
    assert normalize_query("  Peñafrancia   DEMO\tSchool ") == "penafrancia demo school"


def test_tokenize_keeps_quoted_phrases() -> None:
    tokens, phrases = tokenize('"Synthetic Demo" school 01')
    assert tokens == ("synthetic", "demo", "school", "01")
    assert phrases == (("synthetic", "demo"),)


def test_tsquery_uses_prefixes_phrases_and_signed_integers() -> None:
    tokens, phrases = tokenize('"Synthetic City A1-1" school 01')
    expression = build_tsquery(tokens, phrases)
    assert "'synthetic':* <-> 'city':*" in expression
    assert "('1':* | '-1':*)" in expression
    for operator in ("|", "&", "<->", ":*"):
        assert operator in expression
    # Raw input can never inject a tsquery operator through the tokenizer.
    assert "to_tsquery" not in expression
    assert build_tsquery((), ()) == ""


def test_tsquery_expands_search_aliases() -> None:
    expression = build_tsquery(("brgy", "hall"), ())
    assert "'brgy':*" in expression
    assert "'barangay':*" in expression


def test_intent_maps_category_words_and_abbreviations_to_taxonomy() -> None:
    assert parse_query("hospital near Manila").applied_intent[0].value == HEALTH_FACILITY
    assert parse_query("brgy hall").applied_intent[0].value == GOVERNMENT_OFFICE
    assert parse_query("bgy health station").applied_intent[0].value == HEALTH_FACILITY
    assert parse_query("elementary school").applied_intent[0].value == SCHOOL


def test_intent_only_query_removes_consumed_words_and_connectors() -> None:
    parsed = parse_query("hospital in Synthetic City A1-1")
    assert parsed.intent_only is False  # no place lookup supplied, so place is text
    assert "hospital" not in parsed.match_tokens
    assert "in" not in parsed.match_tokens


def test_intent_place_fuzzy_match_and_strips_its_tokens() -> None:
    places = (
        PlaceMatch("municipality_code", "9901001000", "Synthetic City A1-1 (demo)", 0.5),
        PlaceMatch("municipality_code", "9902001000", "Synthetic City A2-1 (demo)", 0.3),
    )
    parsed = parse_query("hospital in Syntheic Cty A1-1", place_matches=places)
    applied = {item.field: item.value for item in parsed.applied_intent}
    assert applied == {"type": HEALTH_FACILITY, "municipality_code": "9901001000"}
    assert parsed.intent_only
    assert parsed.match_tokens == ()


def test_near_identical_places_are_disambiguated_by_query_tokens() -> None:
    places = (
        PlaceMatch("municipality_code", "9901001000", "Synthetic City A1-1 (demo)", 0.844),
        PlaceMatch("municipality_code", "9902001000", "Synthetic City A2-1 (demo)", 0.844),
    )
    parsed = parse_query("hospital in Syntheic Cty A1-1", place_matches=places)
    applied = {item.field: item.value for item in parsed.applied_intent}
    assert applied == {"type": HEALTH_FACILITY, "municipality_code": "9901001000"}


def test_barangay_place_is_never_applied_automatically() -> None:
    places = (PlaceMatch("barangay_code", "0306902005", "Dela Cruz", 1.0),)
    parsed = parse_query("dela cruz", place_matches=places)
    assert not parsed.applied_intent
    assert parsed.suggested_intent
    assert parsed.suggested_intent[0].field == "barangay_code"


def test_ambiguous_places_become_suggestions_only() -> None:
    places = (
        PlaceMatch("municipality_code", "9901001000", "Synthetic City A1-1", 0.5),
        PlaceMatch("municipality_code", "9902001000", "Synthetic City A1-1", 0.49),
    )
    parsed = parse_query("synthetic city a1-1", place_matches=places)
    assert not parsed.applied_intent
    assert parsed.suggested_intent


def test_source_id_detection() -> None:
    assert detect_source_id("SYN-DEPED-0001", ("syn", "deped", "0001")) == "syn-deped-0001"
    assert detect_source_id("syn deped 0001", ("syn", "deped", "0001")) == "syn-deped-0001"
    assert (
        detect_source_id("Synthetic Demo School 01", ("synthetic", "demo", "school", "01")) is None
    )


def test_capability_words_become_applied_capability_intent() -> None:
    parsed = parse_query("dialysis center Cebu")
    applied = {item.field: item.value for item in parsed.applied_intent}
    assert applied.get("capability") == "dialysis_center"
    assert "dialysis" not in parsed.match_tokens

    parsed = parse_query("animal bite treatment")
    applied = {item.field: item.value for item in parsed.applied_intent}
    assert applied.get("capability") == "animal_bite_center"


def test_capability_intent_is_removable_via_ignored_fields() -> None:
    parsed = parse_query("dialysis Cebu", keep_intent_fields={"capability"})
    assert "capability" not in {item.field for item in parsed.active_intent}
    assert "dialysis" in parsed.match_tokens


def test_strip_intent_false_keeps_all_words_for_legacy_search() -> None:
    parsed = parse_query("School 01", strip_intent=False)
    assert parsed.match_tokens == ("school", "01")
    assert parsed.intent_only is False
