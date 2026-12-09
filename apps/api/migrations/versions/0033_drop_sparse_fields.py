"""Drop sparse collections and empty geography metadata.

``core.facility_contacts``, ``core.facility_services`` and ``core.facility_roles``
were populated for at most 1.4% of published facilities. The geography fields
``old_name``, ``city_class`` and ``income_classification`` were empty for 96-100%
of administrative units. None carried a classification the registry actually
holds at scale, so they are removed from canonical storage and the public API.
The source cells remain in preserved releases and source records.

Revision ID: 0033_drop_sparse_fields
Revises: 0032_drop_school_resources
Create Date: 2026-11-27

The field-coverage materialized view projects every declarative field and
references these tables. It is dropped and rebuilt from the current field
definitions before the storage is removed. A fresh database materialises the
current metadata in the baseline migration, so the objects may be absent; the
migration checks first.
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
from sqlalchemy.dialects.postgresql import JSONB

revision = "0033_drop_sparse_fields"
down_revision = "0032_drop_school_resources"
branch_labels = None
depends_on = None

COLLECTIONS = (
    "facility_contacts",
    "facility_services",
    "facility_roles",
)
GEO_COLUMNS = (
    "old_name",
    "city_class",
    "income_classification",
)


def _inspector():
    return inspect(op.get_bind())


def _rebuild_coverage_view() -> None:
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    op.execute(build_definition_sql())
    op.execute(create_index_sql())
    op.execute(f"REFRESH MATERIALIZED VIEW {MV_NAME}")


def upgrade() -> None:
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    inspector = _inspector()
    tables = set(inspector.get_table_names(schema="core"))
    for name in COLLECTIONS:
        if name in tables:
            op.drop_table(name, schema="core")
    columns = {
        column["name"] for column in inspector.get_columns("administrative_units", schema="geo")
    }
    for name in GEO_COLUMNS:
        if name in columns:
            op.drop_column("administrative_units", name, schema="geo")
    _rebuild_coverage_view()


def _recreate_collections() -> None:
    tables = set(_inspector().get_table_names(schema="core"))
    if "facility_contacts" not in tables:
        op.create_table(
            "facility_contacts",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("facility_id", sa.Uuid(), nullable=False),
            sa.Column("contact_type", sa.String(length=30), nullable=False),
            sa.Column("value", sa.String(length=500), nullable=False),
            sa.Column("label", sa.String(length=120), nullable=True),
            sa.Column("source_record_id", sa.Uuid(), nullable=True),
            sa.Column("source_field", sa.String(length=160), nullable=True),
            sa.Column("valid_from", sa.Date(), nullable=True),
            sa.Column("valid_to", sa.Date(), nullable=True),
            sa.Column(
                "review_status",
                sa.String(length=40),
                nullable=False,
                server_default="source_supplied",
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.ForeignKeyConstraint(
                ["facility_id"],
                ["core.facilities.id"],
                name="fk_facility_contacts_facility_id_facilities",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["source_record_id"],
                ["source.records.id"],
                name="fk_facility_contacts_source_record_id_records",
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_facility_contacts"),
            sa.UniqueConstraint(
                "facility_id",
                "contact_type",
                "value",
                "source_record_id",
                name="uq_facility_contact_source",
            ),
            sa.CheckConstraint(
                "contact_type IN ('phone', 'email', 'website', 'opening_hours', 'other')",
                name="ck_facility_contacts_facility_contact_type_allowed",
            ),
            schema="core",
        )
        op.create_index(
            "ix_core_facility_contacts_facility_type",
            "facility_contacts",
            ["facility_id", "contact_type"],
            schema="core",
        )
    if "facility_services" not in tables:
        op.create_table(
            "facility_services",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("facility_id", sa.Uuid(), nullable=False),
            sa.Column("service_code", sa.String(length=80), nullable=False),
            sa.Column("service_name", sa.String(length=200), nullable=True),
            sa.Column("source_record_id", sa.Uuid(), nullable=True),
            sa.Column("source_field", sa.String(length=160), nullable=True),
            sa.Column("valid_from", sa.Date(), nullable=True),
            sa.Column("valid_to", sa.Date(), nullable=True),
            sa.Column("details", JSONB(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.ForeignKeyConstraint(
                ["facility_id"],
                ["core.facilities.id"],
                name="fk_facility_services_facility_id_facilities",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["source_record_id"],
                ["source.records.id"],
                name="fk_facility_services_source_record_id_records",
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_facility_services"),
            sa.UniqueConstraint(
                "facility_id",
                "service_code",
                "source_record_id",
                name="uq_facility_service_source",
            ),
            schema="core",
        )
        op.create_index(
            "ix_core_facility_services_code",
            "facility_services",
            ["service_code"],
            schema="core",
        )
    if "facility_roles" not in tables:
        op.create_table(
            "facility_roles",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("facility_id", sa.Uuid(), nullable=False),
            sa.Column("role_type", sa.String(length=40), nullable=False),
            sa.Column("entity_name", sa.String(length=300), nullable=False),
            sa.Column("entity_type", sa.String(length=50), nullable=True),
            sa.Column("source_record_id", sa.Uuid(), nullable=True),
            sa.Column("valid_from", sa.Date(), nullable=True),
            sa.Column("valid_to", sa.Date(), nullable=True),
            sa.Column("evidence", JSONB(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.ForeignKeyConstraint(
                ["facility_id"],
                ["core.facilities.id"],
                name="fk_facility_roles_facility_id_facilities",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["source_record_id"],
                ["source.records.id"],
                name="fk_facility_roles_source_record_id_records",
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_facility_roles"),
            sa.UniqueConstraint(
                "facility_id",
                "role_type",
                "entity_name",
                "source_record_id",
                name="uq_facility_role_source",
            ),
            sa.CheckConstraint(
                "role_type IN ('OWNER', 'OPERATOR', 'MANAGER', 'HOST', 'LANDLORD', 'FUNDER', "
                "'REGULATOR', 'LICENSOR', 'ACCREDITOR', 'RECOGNITION_AUTHORITY', 'AFFILIATOR')",
                name="ck_facility_roles_facility_role_type_allowed",
            ),
            schema="core",
        )
        op.create_index(
            "ix_core_facility_roles_type",
            "facility_roles",
            ["role_type"],
            schema="core",
        )


def downgrade() -> None:
    # Empty tables are recreated; rows are not fabricated. Source cells remain
    # in the preserved releases.
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {MV_NAME}")
    _recreate_collections()
    columns = {
        column["name"] for column in _inspector().get_columns("administrative_units", schema="geo")
    }
    for name, length in (("old_name", 200), ("city_class", 40), ("income_classification", 40)):
        if name not in columns:
            op.add_column(
                "administrative_units", sa.Column(name, sa.String(length=length)), schema="geo"
            )
    # With the previous code checked out, the declarative field definitions
    # include the restored fields, so the rebuilt view projects them again.
    _rebuild_coverage_view()
