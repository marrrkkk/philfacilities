"""Audit sampling, estimators, agreement, calibration, and provenance census.

Pure tests use a small synthetic frame built in this module (labelled
synthetic test data, never official records). Integration tests run the
frame/provenance code against the seeded synthetic demo database.
"""

from __future__ import annotations

import json

import pytest
from philfacilities_ingest.domain.audit import (
    accuracy_report,
    agreement_report,
    allocate_strata,
    build_frame,
    calibration_report,
    cohens_kappa,
    curated_evidence_violations,
    draw_sample,
    estimate_proportion,
    frame_hash,
    island_group,
    krippendorff_alpha_nominal,
    run_provenance_census,
)


def _frame_row(
    index: int, *, facility_type: str = "school", psgc: str | None = "0403411012"
) -> dict:
    return {
        "facility_key": f"synthetic:{index:04d}",
        "facility_type": facility_type,
        "island_group": island_group(psgc),
        "psgc_code": psgc,
        "source_count": 1 + (index % 3),
        "geometry_cell": "point",
    }


def _synthetic_frame() -> list[dict]:
    rows = [_frame_row(i) for i in range(400)]  # Luzon schools
    rows += [_frame_row(1000 + i, psgc="0700000000") for i in range(100)]  # Visayas schools
    rows += [
        _frame_row(2000 + i, facility_type="health", psgc="1000000000") for i in range(100)
    ]  # Mindanao health
    return rows


def test_island_group_mapping() -> None:
    assert island_group("0403411012") == "Luzon"
    assert island_group("1300000000") == "NCR"
    assert island_group("0700000000") == "Visayas"
    assert island_group("1000000000") == "Mindanao"
    assert island_group(None) == "unknown"
    assert island_group("") == "unknown"


def test_allocation_totals_and_minima() -> None:
    frame = _synthetic_frame()
    allocation = allocate_strata(frame, 60)
    assert sum(allocation.values()) == 60
    assert all(value >= 20 for value in allocation.values())
    assert set(allocation) == {
        "school|Luzon",
        "school|Visayas",
        "health|Mindanao",
    }


def test_draw_sample_is_deterministic_with_weights() -> None:
    frame = _synthetic_frame()
    first = draw_sample(frame, 60, seed=20261203)
    second = draw_sample(frame, 60, seed=20261203)
    assert [row["facility_key"] for row in first] == [row["facility_key"] for row in second]
    assert len(first) == 60
    assert len({row["facility_key"] for row in first}) == 60
    assert all(0 < row["inclusion_probability"] <= 1 for row in first)
    assert all(abs(row["weight"] * row["inclusion_probability"] - 1.0) < 1e-9 for row in first)
    assert frame_hash(frame) == frame_hash(_synthetic_frame())


def test_estimate_proportion_known_answer() -> None:
    rows = [
        {"correct": i < 90, "weight": 1.0, "stratum": "a", "frame_stratum_n": 1000}
        for i in range(100)
    ]
    result = estimate_proportion(rows)
    assert result["estimate"] == pytest.approx(0.90)
    assert result["standard_error"] > 0
    low, high = result["ci_95"]
    assert low < 0.90 < high
    assert result["n"] == 100
    assert result["subgroup_sufficient"] is True


def test_accuracy_report_suppresses_small_subgroups() -> None:
    labels = [
        {"facility_key": f"synthetic:{i:04d}", "field": "display_name", "label": "correct"}
        for i in range(10)
    ]
    report = accuracy_report(labels)
    field = report["fields"]["display_name"]
    assert field["n"] == 10
    assert field["subgroup_sufficient"] is False
    assert report["weighted"] is False


def test_agreement_known_answers() -> None:
    perfect = [("correct", "correct")] * 20 + [("incorrect", "incorrect")] * 20
    assert cohens_kappa(perfect) == pytest.approx(1.0)
    assert krippendorff_alpha_nominal([list(pair) for pair in perfect]) == pytest.approx(1.0)

    chance = [("correct", "incorrect"), ("incorrect", "correct")] * 20
    assert cohens_kappa(chance) == pytest.approx(-1.0, abs=1e-9)

    labels = [
        {
            "facility_key": f"synthetic:{i:04d}",
            "field": "ownership",
            "label": "correct",
            "reviewer": "role:a",
        }
        for i in range(40)
    ] + [
        {
            "facility_key": f"synthetic:{i:04d}",
            "field": "ownership",
            "label": "correct",
            "reviewer": "role:b",
        }
        for i in range(40)
    ]
    report = agreement_report(labels)
    assert report["fields"]["ownership"]["meets_target"] is True


def test_calibration_perfect_predictions_meet_scale() -> None:
    gold = [
        {
            "facility_key": f"synthetic:{i:04d}",
            "field": "display_name",
            "label": "correct" if i < 50 else "incorrect",
        }
        for i in range(100)
    ]
    predictions = [
        {
            "facility_key": f"synthetic:{i:04d}",
            "field": "display_name",
            "probability": 0.95 if i < 50 else 0.05,
        }
        for i in range(100)
    ]
    report = calibration_report(gold, predictions)
    field = report["fields"]["display_name"]
    assert field["decision"] == "scale"
    assert field["sensitivity"] == pytest.approx(1.0)
    assert field["specificity"] == pytest.approx(1.0)
    assert field["expected_calibration_error"] <= 0.10
    assert field["ppi"]["estimate"] is not None


def test_calibration_poor_predictions_are_triage_only() -> None:
    gold = [
        {
            "facility_key": f"synthetic:{i:04d}",
            "field": "location",
            "label": "correct" if i < 50 else "incorrect",
        }
        for i in range(100)
    ]
    predictions = [
        {"facility_key": f"synthetic:{i:04d}", "field": "location", "probability": 0.5}
        for i in range(100)
    ] + [{"facility_key": "synthetic:9000", "field": "display_name", "abstain": True}]
    report = calibration_report(gold, predictions)
    assert report["fields"]["location"]["decision"] == "triage_only"


def test_curated_evidence_violations(tmp_path) -> None:
    corrections = tmp_path / "corrections"
    corrections.mkdir()
    good = {
        "evidence": [{"url": "https://example.org/x", "retrieved_at": "2026-12-03"}],
        "reviewer": "role:reviewer-a",
    }
    bad = {"evidence": [{"url": "http://example.org/x"}], "reviewer": "someone"}
    (corrections / "good.jsonl").write_text(json.dumps(good) + "\n", encoding="utf-8")
    (corrections / "bad.jsonl").write_text(json.dumps(bad) + "\n", encoding="utf-8")
    violations = curated_evidence_violations(tmp_path)
    assert len(violations) == 2
    assert all("bad.jsonl" in item["where"] for item in violations)


@pytest.mark.integration
def test_build_frame_and_provenance_on_demo_database(db_session) -> None:
    frame = build_frame(db_session)
    assert frame
    assert all(row["stratum"] for row in frame)
    drawn = draw_sample(frame, 10, seed=7)
    assert 0 < len(drawn) <= 10

    census = run_provenance_census(db_session)
    assert [item["id"] for item in census["invariants"]] == [f"P{i}" for i in range(1, 11)]
    assert census["violations"] == sum(item["count"] for item in census["invariants"])
    assert all(len(item["sample"]) <= 20 for item in census["invariants"])


@pytest.mark.integration
def test_build_run_dry_run_orchestrates_without_writing(db_session, tmp_path) -> None:
    from philfacilities_ingest.pipeline.build import run_build

    result = run_build(
        db_session,
        apply=False,
        curated_path=None,
        campus_path=None,
        coverage_path=tmp_path / "coverage.json",
        run_provenance=False,
        # The demo DB has synthetic geography only, so the national PSGC pass
        # refuses to run; exercise the orchestrator on a safe subset pass.
        only={"normalize_display_names"},
    )
    assert result["applied"] is False
    assert "finalize_data" in result["stages"]
    assert result["stages"]["finalize_data"]["ok"] is True, result["stages"]
    assert result["logical_hash"]
