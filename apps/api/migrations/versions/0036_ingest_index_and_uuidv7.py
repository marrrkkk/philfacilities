"""Ingestion write-path tuning: ordered UUIDv7 keys and one spatial index.

Two independent hot-path problems are addressed here:

1. High-volume canonical tables used random UUIDv4 primary keys, scattering
   inserts across every leaf page of the B-tree. A server-side ``gen_uuidv7()``
   helper now provides RFC 9562 time-ordered keys for set-based SQL inserts;
   the ORM uses the equivalent Python generator. Existing UUIDv4 rows remain
   valid and are not rewritten.
2. GeoAlchemy created ``core.idx_facility_locations_geom`` automatically while
   the schema already maintained ``ix_core_facility_locations_geom`` on the very
   same column. The duplicate GiST index is dropped, and the model disables the
   automatic spatial index so it never returns.

A covering index on ``source.facility_source_links(source_entity_id,
facility_id)`` supports set-based canonical matching without per-row lookups.
The ``core.attribute_assertions(facility_id, attribute_name)`` index from 0010
is already present and is left untouched.

Revision ID: 0036_uuidv7_and_geom_index
Revises: 0035_purge_stale_attributes
Create Date: 2026-11-30
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import inspect

revision = "0036_uuidv7_and_geom_index"
down_revision = "0035_purge_stale_attributes"
branch_labels = None
depends_on = None

UUID7_TABLES = (
    "core.facilities",
    "core.facility_locations",
    "core.attribute_assertions",
    "source.records",
    "source.facility_source_links",
    "history.facility_change_events",
    "quality.issues",
)

GEN_UUIDV7_SQL = """
CREATE OR REPLACE FUNCTION public.gen_uuidv7() RETURNS uuid
LANGUAGE plpgsql VOLATILE AS $fn$
DECLARE
    -- Reuse gen_random_uuid() as the entropy source so no new extension is
    -- required; the version, variant and timestamp bytes are overwritten.
    bytes bytea := decode(replace(gen_random_uuid()::text, '-', ''), 'hex');
    millis bigint := (extract(epoch FROM clock_timestamp()) * 1000)::bigint;
    counter int;
    i int;
BEGIN
    FOR i IN 0..5 LOOP
        bytes := set_byte(bytes, i, ((millis >> (8 * (5 - i))) & 255)::int);
    END LOOP;
    counter := (nextval('public.uuidv7_seq') % 4096)::int;
    bytes := set_byte(bytes, 6, ((counter >> 4) & 15) | 112);
    bytes := set_byte(bytes, 7, ((counter & 15) << 4) | (get_byte(bytes, 7) & 15));
    bytes := set_byte(bytes, 8, (get_byte(bytes, 8) & 63) | 128);
    RETURN encode(bytes, 'hex')::uuid;
END;
$fn$
"""


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Drop the redundant GeoAlchemy-generated GiST index. The explicit
    #    ix_core_facility_locations_geom index already serves every query.
    op.execute("DROP INDEX IF EXISTS core.idx_facility_locations_geom")

    # 2. Ordered UUID generator. A small sequence supplies the 12-bit sub-ms
    #    counter so even a single transaction inserting thousands of rows emits
    #    ascending keys.
    op.execute("CREATE SEQUENCE IF NOT EXISTS public.uuidv7_seq")
    op.execute(GEN_UUIDV7_SQL)
    for table in UUID7_TABLES:
        op.execute(f"ALTER TABLE {table} ALTER COLUMN id SET DEFAULT public.gen_uuidv7()")

    # 3. Set-based canonical matching by agency entity id. Check by name so a
    #    database built from a newer model snapshot is not broken by re-running.
    inspector = inspect(bind)
    if "facility_source_links" in inspector.get_table_names(schema="source"):
        existing = {
            index["name"]
            for index in inspector.get_indexes("facility_source_links", schema="source")
        }
        if "ix_links_source_entity_facility" not in existing:
            op.create_index(
                "ix_links_source_entity_facility",
                "facility_source_links",
                ["source_entity_id", "facility_id"],
                schema="source",
            )


def downgrade() -> None:
    for table in reversed(UUID7_TABLES):
        op.execute(f"ALTER TABLE {table} ALTER COLUMN id DROP DEFAULT")
    op.execute("DROP FUNCTION IF EXISTS public.gen_uuidv7()")
    op.execute("DROP SEQUENCE IF EXISTS public.uuidv7_seq")
    op.execute("DROP INDEX IF EXISTS source.ix_links_source_entity_facility")
    # The automatic spatial index is intentionally not restored: the explicit
    # ix_core_facility_locations_geom index remains the single GiST index.
