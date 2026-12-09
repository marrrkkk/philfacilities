"""Drop the nearly empty DOE contract type.

``utility.profiles.contract_type`` was populated for 24 of 661 utility profiles
(3.6%). The cell remains in the preserved DOE release and source record; it is
no longer materialised as a canonical field or exposed by the API.

Revision ID: 0034_drop_utility_contract_type
Revises: 0033_drop_sparse_fields
Create Date: 2026-11-27

A fresh database materialises the current metadata in the baseline migration,
so the column may be absent; the migration checks first.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0034_drop_utility_contract_type"
down_revision = "0033_drop_sparse_fields"
branch_labels = None
depends_on = None

TABLE_NAME = "profiles"
SCHEMA = "utility"
COLUMN_NAME = "contract_type"


def _columns() -> set[str]:
    return {
        column["name"] for column in inspect(op.get_bind()).get_columns(TABLE_NAME, schema=SCHEMA)
    }


def upgrade() -> None:
    if COLUMN_NAME in _columns():
        op.drop_column(TABLE_NAME, COLUMN_NAME, schema=SCHEMA)


def downgrade() -> None:
    # Source cells stay in the preserved releases; the column is recreated empty.
    if COLUMN_NAME not in _columns():
        op.add_column(
            TABLE_NAME,
            sa.Column(COLUMN_NAME, sa.String(length=80), nullable=True),
            schema=SCHEMA,
        )
