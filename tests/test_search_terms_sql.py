"""The search-vocabulary view must fold case and accents in one pass."""

from __future__ import annotations

from philfacilities_core.db.search_terms import MV_NAME, search_terms_view_sql


def test_view_uses_single_translate_pass() -> None:
    sql = search_terms_view_sql()
    assert MV_NAME in sql
    # No separate lower() wrapper: case folding lives inside translate().
    assert "lower(" not in sql
    assert sql.count("translate(") == 4
    # Token shape and the rights gate must survive the optimisation.
    assert "'[^[:alnum:]]+'" in sql
    assert "datasets.publication_status" in sql
    assert "releases.publication_status" in sql
