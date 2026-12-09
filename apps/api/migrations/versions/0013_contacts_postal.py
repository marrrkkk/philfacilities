"""Add source-linked facility contacts and postal codes.

Revision ID: 0013_contacts_postal
Revises: 0012_merge_0011_heads
Create Date: 2026-11-17

Contacts are separate rows because a facility can have several institutional
channels from several sources. The postal code is a source-supplied part of the
address, not a value derived from PSGC or geocoding.

The baseline migration materialises the current SQLAlchemy metadata, so the
table and column can already exist on a fresh database. The migration checks
first.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0013_contacts_postal"
down_revision = "0012_merge_0011_heads"
branch_labels = None
depends_on = None


def _location_columns() -> set[str]:
    return {
        column["name"]
        for column in inspect(op.get_bind()).get_columns("facility_locations", schema="core")
    }


def upgrade() -> None:
    if "postal_code" not in _location_columns():
        op.add_column(
            "facility_locations",
            sa.Column("postal_code", sa.String(length=20), nullable=True),
            schema="core",
        )
    # The model is removed in 0033. A fresh database no longer has this table;
    # the historical DDL is kept here for deployments upgrading from 0012.
    if not inspect(op.get_bind()).has_table("facility_contacts", schema="core"):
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


def downgrade() -> None:
    if inspect(op.get_bind()).has_table("facility_contacts", schema="core"):
        op.drop_table("facility_contacts", schema="core")
    if "postal_code" in _location_columns():
        op.drop_column("facility_locations", "postal_code", schema="core")
