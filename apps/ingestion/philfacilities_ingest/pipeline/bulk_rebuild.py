"""Opt-in index deferral for scratch national rebuilds.

Search indexes (trigram and `tsvector` GIN) are read-side conveniences. On a
national rebuild from an empty database they are maintained on every one of
millions of inserts while nobody can query them. `--bulk-rebuild` drops them
for the duration of the run and recreates them once, with parallel maintenance
workers and a larger work memory, before the final materialized-view refresh.

The list mirrors the index declarations in `models.py`, migration `0006`, and
migrations `0028`/`0029`. Unique indexes are never deferred.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

DEFERRED_GIN_INDEXES: tuple[tuple[str, str, str, str], ...] = (
    (
        "core",
        "facilities",
        "ix_core_facilities_display_name_trgm",
        "CREATE INDEX ix_core_facilities_display_name_trgm ON core.facilities "
        "USING gin (display_name gin_trgm_ops)",
    ),
    (
        "core",
        "facilities",
        "ix_core_facilities_official_name_trgm",
        "CREATE INDEX ix_core_facilities_official_name_trgm ON core.facilities "
        "USING gin (official_name gin_trgm_ops)",
    ),
    (
        "core",
        "facilities",
        "ix_core_facilities_search_vector",
        "CREATE INDEX ix_core_facilities_search_vector "
        "ON core.facilities USING gin (search_vector)",
    ),
    (
        "core",
        "facility_locations",
        "ix_core_facility_locations_address_trgm",
        "CREATE INDEX ix_core_facility_locations_address_trgm ON core.facility_locations "
        "USING gin (address_text gin_trgm_ops)",
    ),
    (
        "core",
        "facility_locations",
        "ix_core_facility_locations_search_vector",
        "CREATE INDEX ix_core_facility_locations_search_vector "
        "ON core.facility_locations USING gin (search_vector)",
    ),
    (
        "geo",
        "administrative_units",
        "ix_geo_admin_units_name_trgm",
        "CREATE INDEX ix_geo_admin_units_name_trgm ON geo.administrative_units "
        "USING gin (name gin_trgm_ops)",
    ),
    (
        "geo",
        "administrative_units",
        "ix_geo_admin_units_search_vector",
        "CREATE INDEX ix_geo_admin_units_search_vector "
        "ON geo.administrative_units USING gin (search_vector)",
    ),
    (
        "source",
        "records",
        "ix_source_records_source_key_trgm",
        "CREATE INDEX ix_source_records_source_key_trgm ON source.records "
        "USING gin (source_record_key gin_trgm_ops)",
    ),
    (
        "source",
        "records",
        "ix_source_records_search_vector",
        "CREATE INDEX ix_source_records_search_vector ON source.records USING gin (search_vector)",
    ),
)


class deferred_search_indexes:
    """Drop the search indexes on entry and rebuild them on exit.

    The exit path runs even if ingestion fails: an interrupted rebuild must not
    leave the database without its read-side indexes.
    """

    def __init__(self, session: Session) -> None:
        self.session = session
        self.dropped: list[tuple[str, str, str, str]] = []

    def __enter__(self) -> deferred_search_indexes:
        for spec in DEFERRED_GIN_INDEXES:
            schema, table, name, _create = spec
            exists = self.session.execute(
                text(
                    "SELECT 1 FROM pg_indexes "
                    "WHERE schemaname = :schema AND tablename = :table AND indexname = :name"
                ),
                {"schema": schema, "table": table, "name": name},
            ).first()
            if exists:
                self.session.execute(text(f"DROP INDEX {schema}.{name}"))
                self.dropped.append(spec)
        self.session.commit()
        return self

    def __exit__(self, *_exc: object) -> None:
        if not self.dropped:
            return
        if _exc and any(value is not None for value in _exc):
            # A failed run must not leave recreate statements in an aborted txn.
            self.session.rollback()
        self.session.execute(text("SET LOCAL maintenance_work_mem = '512MB'"))
        self.session.execute(text("SET LOCAL max_parallel_maintenance_workers = 4"))
        for _schema, _table, _name, create_sql in self.dropped:
            self.session.execute(text(create_sql))
        self.session.commit()

    def as_dict(self) -> dict[str, Any]:
        return {"deferred_indexes": [spec[2] for spec in self.dropped]}
