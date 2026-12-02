"""Materialized-view refresh deferral for batch ingestion."""

from __future__ import annotations

import contextlib
from types import SimpleNamespace

from philfacilities_ingest import source_runner
from philfacilities_ingest.pipeline import runner


def test_run_options_expose_defer_flag() -> None:
    options = source_runner.RunOptions(defer_mv_refresh=True, reprocess=True)
    assert options.as_kwargs() == {
        "reprocess": True,
        "force_reapply": False,
        "dry_run": False,
        "enqueue_matches": False,
        "defer_mv_refresh": True,
    }


def test_run_selection_defers_and_refreshes_once(monkeypatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(source_runner, "select_keys", lambda keys, **kwargs: ["a", "b"])
    monkeypatch.setattr(
        source_runner,
        "run_source",
        lambda *args, **kwargs: calls.append(kwargs["defer_mv_refresh"]) or [],
    )
    monkeypatch.setattr(
        "philfacilities_ingest.pipeline.coverage_refresh.refresh_all_mvs",
        lambda session: calls.append("refresh"),
    )

    results = source_runner.run_selection(object(), object())

    assert results == []
    assert calls == [True, True, "refresh"]


def test_run_selection_can_keep_per_release_refresh(monkeypatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(source_runner, "select_keys", lambda keys, **kwargs: ["a"])
    monkeypatch.setattr(
        source_runner,
        "run_source",
        lambda *args, **kwargs: calls.append(kwargs["defer_mv_refresh"]) or [],
    )
    monkeypatch.setattr(
        "philfacilities_ingest.pipeline.coverage_refresh.refresh_all_mvs",
        lambda session: calls.append("refresh"),
    )

    source_runner.run_selection(object(), object(), defer_mv_refresh=False)

    assert calls == [False]


def test_run_ingestion_forwards_defer_flag(monkeypatch) -> None:
    captured: dict[str, object] = {}
    monkeypatch.setattr(
        runner, "dataset_ingestion_lock", lambda *args, **kwargs: contextlib.nullcontext()
    )
    monkeypatch.setattr(
        runner,
        "_run_ingestion_locked",
        lambda **kwargs: captured.update(kwargs) or "sentinel",
    )

    spec = SimpleNamespace(agency_code="agency", dataset_slug="dataset")
    result = runner.run_ingestion(
        spec=spec, adapter=object(), session=object(), defer_mv_refresh=True
    )

    assert result == "sentinel"
    assert captured["defer_mv_refresh"] is True
