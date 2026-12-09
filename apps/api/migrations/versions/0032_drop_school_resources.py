"""Drop school resource observations.

``school.resource_observations`` held dated ICT/WASH counts for schools. Across
all 229,283 published facilities the collection was populated for zero of them,
and the table was empty in the working database. The source cells remain in the
preserved DepEd release artifacts and source records; they are no longer
materialised as canonical child rows or exposed by the API.

Revision ID: 0032_drop_school_resources
Revises: 0031_drop_public_access_class
Create Date: 2026-11-27

The field-coverage materialized view projects every declarative field and
therefore references this table. It is dropped and rebuilt from the current
field definitions before the table is removed. A fresh database materialises
the current metadata in the baseline migration, so the table may be absent;
the migration checks first.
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

revision = "0032_drop_school_resources"
down_revision = "0031_drop_public_access_class"
branch_labels = None
depends_on = None

TABLE_NAME = "resource_observations"
SCHEMA = "school"
INDEX_NAME = "ix_school_resource_facility_year"


def _has_table() -> bool:
    return TABLE_NAME in inspect(op.get_bind()).get_table_names(schema=SCHEMA)


def _rebuild_coverage_view() -> None:
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    op.execute(build_definition_sql())
    op.execute(create_index_sql())
    op.execute(f"REFRESH MATERIALIZED VIEW {MV_NAME}")


def upgrade() -> None:
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    if _has_table():
        op.drop_table(TABLE_NAME, schema=SCHEMA)
    _rebuild_coverage_view()


def downgrade() -> None:
    # The source cells stay in the preserved releases, so the table can be
    # recreated empty. Derived rows are not fabricated.
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    if not _has_table():
        op.create_table(
            TABLE_NAME,
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("facility_id", sa.Uuid(), nullable=False),
            sa.Column("school_year", sa.String(length=20), nullable=False),
            sa.Column("resource_category", sa.String(length=80), nullable=False),
            sa.Column("resource_code", sa.String(length=80), nullable=False),
            sa.Column("value_numeric", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("value_text", sa.Text(), nullable=True),
            sa.Column("unit", sa.String(length=40), nullable=True),
            sa.Column("source_record_id", sa.Uuid(), nullable=True),
            sa.Column(
                "observed_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["facility_id"],
                ["core.facilities.id"],
                name="fk_resource_observations_facility_id_facilities",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["source_record_id"],
                ["source.records.id"],
                name="fk_resource_observations_source_record_id_records",
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_resource_observations"),
            sa.UniqueConstraint(
                "facility_id",
                "school_year",
                "resource_code",
                "source_record_id",
                name="uq_resource_observation",
            ),
            schema=SCHEMA,
        )
        op.create_index(
            INDEX_NAME,
            TABLE_NAME,
            ["facility_id", "school_year"],
            schema=SCHEMA,
        )
    # With the previous code checked out, the declarative field definitions
    # include the restored collection, so the rebuilt view projects it again.
    _rebuild_coverage_view()
