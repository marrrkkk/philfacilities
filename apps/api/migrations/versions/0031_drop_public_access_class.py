"""Drop the unused public access class.

``core.facilities.public_access_class`` was introduced with the inclusion model
but never became a usable public field: 226,675 of 229,283 published facilities
(98.86%) carried ``UNKNOWN``. Keeping a near-constant column implied a
classification the registry does not actually hold, so the field is removed from
canonical storage, ingestion, the API, and the web client. Free-text
``access_conditions`` and the ``PUBLIC_ACCESS_VENUE`` inclusion class are
unrelated and stay.

Revision ID: 0031_drop_public_access_class
Revises: 0030_map_viewport_index
Create Date: 2026-11-26

The field-coverage materialized view projects every declarative field and
therefore references this column. It is dropped and rebuilt from the current
field definitions before the column is removed. A fresh database materialises
the current metadata in the baseline migration, so the column may be absent;
the migration checks first.

Derived rows can still name the removed attribute after the canonical column is
gone. They are projections of source claims and review activity, not source
truth: the raw payloads stay in ``source.records`` and the canonical value is
already dropped. The upgrade deletes them so the field cannot leak through
field-level assertions, fusion reports, the change feed, or correction intake.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from philfacilities_api.services.coverage_mv import (
    MV_NAME,
    build_definition_sql,
    create_index_sql,
)
from sqlalchemy import inspect

revision = "0031_drop_public_access_class"
down_revision = "0030_map_viewport_index"
branch_labels = None
depends_on = None

TABLE_NAME = "facilities"
SCHEMA = "core"
COLUMN_NAME = "public_access_class"

# Derived tables that name an attribute. Rows for the removed field are deleted
# in the upgrade; they are projections, not source truth.
DERIVED_ATTRIBUTE_TABLES = (
    ("core", "attribute_assertions"),
    ("core", "facility_attribute_fusions"),
    ("history", "facility_change_events"),
    ("quality", "correction_suggestions"),
)


def _has_column() -> bool:
    columns = inspect(op.get_bind()).get_columns(TABLE_NAME, schema=SCHEMA)
    return any(column["name"] == COLUMN_NAME for column in columns)


def _delete_derived_rows() -> None:
    for schema, table in DERIVED_ATTRIBUTE_TABLES:
        statement = sa.text(
            f'DELETE FROM "{schema}"."{table}" WHERE attribute_name = :attribute'
        ).bindparams(attribute=COLUMN_NAME)
        op.execute(statement)


def _rebuild_coverage_view() -> None:
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    op.execute(build_definition_sql())
    op.execute(create_index_sql())
    op.execute(f"REFRESH MATERIALIZED VIEW {MV_NAME}")


def upgrade() -> None:
    # The view's SQL depends on the column, so it must be replaced before the
    # column can be dropped.
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    if _has_column():
        op.drop_column(TABLE_NAME, COLUMN_NAME, schema=SCHEMA)
    _delete_derived_rows()
    _rebuild_coverage_view()


def downgrade() -> None:
    # Rows deleted by the upgrade are not restored: they were derived from source
    # claims that remain in ``source.records``, and the restored column defaults
    # to ``UNKNOWN``.
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    if not _has_column():
        op.add_column(
            TABLE_NAME,
            sa.Column(
                COLUMN_NAME,
                sa.String(length=40),
                nullable=False,
                server_default="UNKNOWN",
            ),
            schema=SCHEMA,
        )
    # With the previous code checked out, the declarative field definitions
    # include the restored field, so the rebuilt view projects it again.
    _rebuild_coverage_view()
