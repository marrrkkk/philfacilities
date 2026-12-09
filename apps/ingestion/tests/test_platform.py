"""Platform portability: ingestion imports must work without Unix-only stdlib.

Regression: ``pipeline/runner.py`` imported ``resource`` at top level, so on
Windows importing the pipeline (and collecting 26 test modules) failed with
``ModuleNotFoundError: No module named 'resource'``.
"""

from __future__ import annotations


def test_pipeline_runner_importable_on_any_platform():
    import philfacilities_ingest.pipeline.runner  # noqa: F401


def test_peak_rss_mb_returns_float_or_none_never_raises():
    from philfacilities_ingest.platform import peak_rss_mb

    value = peak_rss_mb()
    assert value is None or (isinstance(value, float) and value > 0)
