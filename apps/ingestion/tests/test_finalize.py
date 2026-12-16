"""The finalize orchestrator applies reviewed inputs in dependency order."""

from __future__ import annotations

import json

from philfacilities_ingest import source_runner
from philfacilities_ingest.pipeline import finalize


def test_finalize_orders_curated_campus_and_coverage(monkeypatch, tmp_path) -> None:
    calls: list[tuple[str, str]] = []

    def fake_curated(session, path, *, only, apply, schema_path=None):
        calls.append(("curated", only[0]))
        return {"applied": 0, "dry_run": not apply}

    def fake_reconcile(session, path, *, apply, **kwargs):
        calls.append(("campus", str(path)))
        return {"totals": {"created_edges": 0}}

    def fake_coverage(session, path):
        calls.append(("coverage", str(path)))
        return {
            "classes": {"linked": 1, "single_unit": 0, "unresolved": 0, "not_a_campus": 0},
            "linked_share_top_500": 1.0,
            "top_500_size": 1,
            "top_500_linked": 1,
            "top_500_unresolved": 0,
            "candidates": [{"candidate_key": "manifest:fixture"}],
            "unresolved": [],
        }

    monkeypatch.setattr(finalize, "apply_curated", fake_curated)
    monkeypatch.setattr(finalize, "reconcile_campuses", fake_reconcile)
    monkeypatch.setattr(finalize, "campus_coverage_report", fake_coverage)

    curated_path = tmp_path / "curated"
    campus_path = tmp_path / "campuses"
    coverage_path = tmp_path / "coverage.json"
    results = finalize.finalize_data(
        object(),
        apply=False,
        only={
            "curated_corrections",
            "curated_identity",
            "campus_reconcile",
            "campus_coverage",
        },
        curated_path=curated_path,
        campus_path=campus_path,
        coverage_path=coverage_path,
    )

    assert [call[0] for call in calls] == ["curated", "curated", "campus", "coverage"]
    assert [call[1] for call in calls[:2]] == ["corrections", "identity"]
    assert results["campus_coverage"]["candidates"] == 1
    assert results["campus_coverage"]["output"] == str(coverage_path)
    written = json.loads(coverage_path.read_text(encoding="utf-8"))
    assert written["candidates"][0]["candidate_key"] == "manifest:fixture"


def test_source_runner_finalize_uses_repo_defaults(monkeypatch) -> None:
    captured: dict[str, object] = {}
    monkeypatch.setattr(source_runner, "select_keys", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        "philfacilities_ingest.pipeline.coverage_refresh.refresh_all_mvs",
        lambda session: None,
    )

    def fake_finalize(session, **kwargs):
        captured.update(kwargs)
        return {"applied": True}

    monkeypatch.setattr(finalize, "finalize_data", fake_finalize)

    results = source_runner.run_selection(object(), object(), finalize=True)

    assert captured["curated_path"] == finalize.DEFAULT_CURATED_ROOT
    assert captured["campus_path"] == finalize.DEFAULT_CAMPUS_ROOT
    assert captured["coverage_path"] == finalize.DEFAULT_COVERAGE_PATH
    assert captured["polygons_path"] == finalize.DEFAULT_POLYGONS_ROOT
    assert results[0]["key"] == "finalize-data"


def test_finalize_library_defaults_skip_reviewed_inputs() -> None:
    results = finalize.finalize_data(
        object(),
        apply=False,
        only={
            "curated_corrections",
            "curated_identity",
            "campus_reconcile",
            "campus_coverage",
        },
    )
    assert results["curated_corrections"] == {"skipped": "no --curated-path"}
    assert results["curated_identity"] == {"skipped": "no --curated-path"}
    assert results["campus_reconcile"] == {"skipped": "no --campus-path"}
    assert results["campus_coverage"] == {"skipped": "no --campus-path"}
    assert results["psgc_polygon_validation"] == {"skipped": "not selected"}


def test_finalize_runs_polygon_validation_with_supplied_path(monkeypatch, tmp_path) -> None:
    calls: list[str] = []

    def fake_polygons(session, polygons_dir, *, apply):
        calls.append(str(polygons_dir))
        return {"applied": 1 if apply else 0}

    monkeypatch.setattr(finalize, "fill_location_psgc_from_polygons", fake_polygons)
    results = finalize.finalize_data(
        object(),
        apply=False,
        only={"psgc_polygon_validation"},
        polygons_path=tmp_path,
    )
    assert calls == [str(tmp_path)]
    assert results["psgc_polygon_validation"] == {"applied": 0}
