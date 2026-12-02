"""Add full-text search vectors and the did-you-mean vocabulary.

Revision ID: 0028_smart_search
Revises: 0027_correction_suggestions
Create Date: 2026-11-24

The directory search currently matches substrings with ``ILIKE``. This migration
adds derived, generated ``tsvector`` columns (FTS for token/phrase matching and
ranking) alongside the existing trigram indexes (typo fallback). A dedicated
text search config fixes the analysis rules so no environment depends on the
server's ``default_text_search_config``. ``simple`` is deliberate: this is a
registry of names, places and identifiers, so stemming and stop words would
destroy exact tokens.

Accent folding uses SQL ``translate()`` with the shared one-character map from
``text_normalization``. ``pg_trgm`` is required; ``unaccent`` is optional. When
the extension is available it is added to the config as a second filter, but
search works without it (verified against a PostgreSQL 17 host that has no
unaccent extension). The owning objects are here rather than in ``models.py`` so
the baseline migration can materialise the tables before this config exists.
"""

from __future__ import annotations

from alembic import op
from philfacilities_api.search_terms_sql import (
    MV_NAME,
    create_index_statements,
    search_terms_view_sql,
)
from philfacilities_api.text_normalization import sql_fold
from sqlalchemy import inspect, text

revision = "0028_smart_search"
down_revision = "0027_correction_suggestions"
branch_labels = None
depends_on = None

CONFIG = "philfacilities"


def _vector_part(column: str, weight: str) -> str:
    folded = sql_fold(f"coalesce({column}, '')")
    return f"setweight(to_tsvector('philfacilities', {folded}), '{weight}')"


VECTORS = (
    (
        "core",
        "facilities",
        "ix_core_facilities_search_vector",
        " || ".join(
            (
                _vector_part("display_name", "A"),
                _vector_part("official_name", "A"),
                _vector_part("slug", "B"),
            )
        ),
    ),
    (
        "source",
        "records",
        "ix_source_records_search_vector",
        _vector_part("source_record_key", "A"),
    ),
    (
        "core",
        "facility_locations",
        "ix_core_facility_locations_search_vector",
        _vector_part("address_text", "B"),
    ),
    (
        "geo",
        "administrative_units",
        "ix_geo_admin_units_search_vector",
        _vector_part("name", "A"),
    ),
)


def _config_exists() -> bool:
    return bool(
        op.get_bind()
        .execute(text("SELECT 1 FROM pg_ts_config WHERE cfgname = :name"), {"name": CONFIG})
        .first()
    )


def _matview_exists() -> bool:
    return bool(
        op.get_bind()
        .execute(
            text(
                "SELECT 1 FROM pg_matviews "
                "WHERE schemaname = 'stats' AND matviewname = 'search_terms'"
            )
        )
        .first()
    )


def _try_enable_unaccent() -> bool:
    """Best effort: a failed CREATE must not abort the surrounding migration."""

    bind = op.get_bind()
    try:
        with bind.begin_nested():
            bind.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
        return True
    except Exception:  # pragma: no cover - depends on the target Postgres
        return False


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    unaccent = _try_enable_unaccent()

    if not _config_exists():
        op.execute(f"CREATE TEXT SEARCH CONFIGURATION {CONFIG} (COPY = simple)")
        dictionaries = "unaccent, simple" if unaccent else "simple"
        op.execute(
            f"""ALTER TEXT SEARCH CONFIGURATION {CONFIG}
                ALTER MAPPING FOR asciiword, word, numword, asciihword, hword,
                                 hword_asciipart, hword_part, hword_numpart, numhword
                WITH {dictionaries}"""
        )

    inspector = inspect(op.get_bind())
    for schema, table, index_name, expression in VECTORS:
        columns = {column["name"] for column in inspector.get_columns(table, schema=schema)}
        if "search_vector" not in columns:
            op.execute(
                f"ALTER TABLE {schema}.{table} ADD COLUMN search_vector tsvector "
                f"GENERATED ALWAYS AS ({expression}) STORED"
            )
        indexes = {index["name"] for index in inspector.get_indexes(table, schema=schema)}
        if index_name not in indexes:
            op.execute(f"CREATE INDEX {index_name} ON {schema}.{table} USING gin (search_vector)")

    if not _matview_exists():
        op.execute(f"{search_terms_view_sql()} WITH NO DATA")
        for statement in create_index_statements():
            op.execute(statement)
        op.execute(f"REFRESH MATERIALIZED VIEW {MV_NAME}")


def downgrade() -> None:
    if _matview_exists():
        op.execute(f"DROP MATERIALIZED VIEW {MV_NAME}")
    for _schema, _table, index_name, _expression in reversed(VECTORS):
        op.execute(f"DROP INDEX IF EXISTS {index_name}")
    for schema, table, _index_name, _expression in reversed(VECTORS):
        op.execute(f"ALTER TABLE {schema}.{table} DROP COLUMN IF EXISTS search_vector")
    if _config_exists():
        op.execute(f"DROP TEXT SEARCH CONFIGURATION {CONFIG}")
    # Never drop unaccent here: another extension or database object may use it.
