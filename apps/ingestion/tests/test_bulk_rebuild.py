"""Scratch rebuilds defer then restore every search GIN index."""

from __future__ import annotations

from philfacilities_ingest.pipeline.bulk_rebuild import (
    DEFERRED_GIN_INDEXES,
    deferred_search_indexes,
)


class _Result:
    def __init__(self, rows: list[tuple]) -> None:
        self.rows = rows

    def first(self):
        return self.rows[0] if self.rows else None


class _Session:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.commits = 0
        self.rollbacks = 0

    def execute(self, statement, params=None):
        rendered = str(statement)
        self.calls.append(rendered)
        if rendered.startswith("SELECT 1 FROM pg_indexes"):
            return _Result([(1,)])
        return _Result([])

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def test_indexes_are_dropped_and_recreated_once() -> None:
    session = _Session()
    with deferred_search_indexes(session) as rebuilt:
        assert len(rebuilt.dropped) == len(DEFERRED_GIN_INDEXES)

    drops = [call for call in session.calls if call.startswith("DROP INDEX")]
    creates = [call for call in session.calls if call.startswith("CREATE INDEX")]
    assert len(drops) == len(DEFERRED_GIN_INDEXES)
    assert len(creates) == len(DEFERRED_GIN_INDEXES)
    assert any("maintenance_work_mem" in call for call in session.calls)
    assert any("max_parallel_maintenance_workers" in call for call in session.calls)
    assert session.commits == 2
    assert session.rollbacks == 0


def test_failed_run_restores_indexes_after_rollback() -> None:
    session = _Session()
    try:
        with deferred_search_indexes(session):
            raise RuntimeError("ingest failed")
    except RuntimeError:
        pass

    assert session.rollbacks == 1
    assert sum(call.startswith("CREATE INDEX") for call in session.calls) == len(
        DEFERRED_GIN_INDEXES
    )


def test_unique_indexes_are_never_deferred() -> None:
    assert all("unique" not in create.lower() for *__, create in DEFERRED_GIN_INDEXES)
