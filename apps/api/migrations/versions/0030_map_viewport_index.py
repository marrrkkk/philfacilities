"""Add a covering viewport index for current map locations.

Revision ID: 0030_map_viewport_index
Revises: 0029_search_terms_rights_gate
Create Date: 2026-11-26

The map endpoint probes current locations by numeric viewport bounds and then
joins the facility row for the publication gate. The existing partial GiST
index is tuned for geometry intersection, which made a national probe build a
bitmap over every current location before applying the limit. This partial
btree covers ``(latitude, longitude)`` and carries ``facility_id`` so the probe
can stop after one page for sparse viewports and still avoid heap reads for
the coordinate columns. It does not change the geometry index or any stored
coordinate.

The baseline migration materialises the current metadata, so a fresh database
may already have the index. The migration checks before creating it.
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import inspect, text

revision = "0030_map_viewport_index"
down_revision = "0029_search_terms_rights_gate"
branch_labels = None
depends_on = None

INDEX_NAME = "ix_core_facility_locations_current_lat_lon"
TABLE_NAME = "facility_locations"
SCHEMA = "core"


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    existing = {index["name"] for index in inspector.get_indexes(TABLE_NAME, schema=SCHEMA)}
    if INDEX_NAME not in existing:
        op.create_index(
            INDEX_NAME,
            TABLE_NAME,
            ["latitude", "longitude"],
            unique=False,
            schema=SCHEMA,
            postgresql_include=["facility_id"],
            postgresql_where=text("is_current"),
        )


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name=TABLE_NAME, schema=SCHEMA)
