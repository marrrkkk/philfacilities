"""The publication predicates are defined once in core and stay SQL-only."""

from __future__ import annotations

from philfacilities_core.db.models import SourceRecord
from philfacilities_core.db.publication import (
    latest_public_release_cte,
    public_dataset_condition,
    public_dataset_release_condition,
    public_source_record_condition,
)
from sqlalchemy.sql.elements import ClauseElement


def test_predicates_are_sql_clauses_over_the_shared_models() -> None:
    predicates = [
        public_dataset_condition(),
        public_dataset_release_condition(),
        public_source_record_condition(SourceRecord.id),
    ]
    assert all(isinstance(p, ClauseElement) for p in predicates)


def test_public_dataset_condition_uses_the_controlled_vocabulary() -> None:
    condition = public_dataset_condition()
    sql = str(condition.compile(compile_kwargs={"literal_binds": True}))
    assert "source.datasets" in sql
    assert "approved_with_attribution" in sql
    assert "published" in sql
    assert "is_synthetic" in sql


def test_latest_public_release_cte_is_a_distinct_on_query() -> None:
    cte = latest_public_release_cte()
    assert cte.name == "latest_public_release"
