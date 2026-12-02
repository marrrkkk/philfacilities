"""Deterministic OSM location preference for facilities with an OSM claim.

Ingestion may apply several source-linked locations to one canonical facility in
any order. A facility with a published OSM feature already has a better
community map point than an address-only or coarser claim from another source,
so this pass promotes that OSM point to current. The displaced row stays as
history with its own provenance; nothing is deleted or guessed.

The pass is set-based: one query ranks OSM candidates and current rows together,
and apply mode issues a fixed number of SQL statements regardless of how many
facilities are touched (no per-row SELECT/flush cycle).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

PREFERENCE_VERSION = "osm-location-preference-v1"
CHANGE_TYPE = "osm_location_preferred"
OSM_DATASET_PREFIX = "osm-"

# One statement ranks the newest OSM point per facility and, in the same query,
# resolves the existing current row. The old implementation ran this query and
# then one SELECT per candidate; the join below keeps memory and round trips
# bounded for a national rebuild.
OSM_LOCATION_SQL = """
with osm as (
    select distinct on (f.id)
        f.id as facility_id,
        l.id as location_id,
        l.source_record_id,
        l.latitude,
        l.longitude,
        l.precision,
        l.method,
        d.slug as dataset
    from core.facilities f
    join core.facility_locations l on l.facility_id = f.id
    join source.records r on r.id = l.source_record_id
    join source.releases rel on rel.id = r.release_id
    join source.datasets d on d.id = rel.dataset_id
    where d.slug like :prefix
      and l.latitude is not null
      and l.longitude is not null
    order by f.id, l.created_at desc, l.id desc
),
current_location as (
    select distinct on (facility_id)
        facility_id,
        id as current_id,
        latitude as current_latitude,
        longitude as current_longitude,
        precision as current_precision
    from core.facility_locations
    where is_current
      and facility_id in (select facility_id from osm)
    order by facility_id, created_at desc, id desc
)
select osm.*,
       current_location.current_id,
       current_location.current_latitude,
       current_location.current_longitude,
       current_location.current_precision
from osm
left join current_location on current_location.facility_id = osm.facility_id
"""

# Arrays are bound positionally: unnest(a, b, ...) pairs by row index. This
# avoids a temp table while keeping one statement per write stage.
PROMOTE_CURRENT_SQL = text("""
update core.facility_locations l
set is_current = false, valid_to = :today
from (
    select unnest(CAST(:facility_ids AS uuid[])) as facility_id,
           unnest(CAST(:location_ids AS uuid[])) as location_id
) as promote
where l.is_current
  and l.facility_id = promote.facility_id
  and l.id <> promote.location_id
""")

PROMOTE_OSM_SQL = text("""
update core.facility_locations
set is_current = true, valid_to = null
where id = any(CAST(:location_ids AS uuid[]))
""")

CHANGE_EVENT_SQL = text("""
insert into history.facility_change_events (
    id, facility_id, change_type, attribute_name, old_value, new_value,
    source_record_id, changed_by
)
select public.gen_uuidv7(),
       promote.facility_id,
       :change_type,
       'location.latitude',
       jsonb_build_object(
           'latitude', case when promote.current_latitude is null
                              or promote.current_latitude = 0 then null
                            else promote.current_latitude::text end,
           'longitude', case when promote.current_longitude is null
                               or promote.current_longitude = 0 then null
                             else promote.current_longitude::text end,
           'precision', promote.current_precision
       ),
       jsonb_build_object(
           'latitude', promote.latitude::text,
           'longitude', promote.longitude::text,
           'precision', promote.precision
       ),
       promote.source_record_id,
       :changed_by
from (
    select unnest(CAST(:facility_ids AS uuid[])) as facility_id,
           unnest(CAST(:source_record_ids AS uuid[])) as source_record_id,
           unnest(CAST(:location_ids AS uuid[])) as location_id,
           unnest(CAST(:old_latitudes AS numeric[])) as current_latitude,
           unnest(CAST(:old_longitudes AS numeric[])) as current_longitude,
           unnest(CAST(:old_precisions AS text[])) as current_precision,
           unnest(CAST(:latitudes AS numeric[])) as latitude,
           unnest(CAST(:longitudes AS numeric[])) as longitude,
           unnest(CAST(:precisions AS text[])) as precision
) as promote
""")

ASSERTION_SQL = text("""
insert into core.attribute_assertions (
    id, facility_id, attribute_name, source_record_id, source_field,
    raw_value, normalized_value, transformation_version, review_status
)
select public.gen_uuidv7(),
       promote.facility_id,
       claim.attribute,
       promote.source_record_id,
       :source_field,
       claim.value,
       claim.value,
       :version,
       'source_supplied'
from (
    select unnest(CAST(:facility_ids AS uuid[])) as facility_id,
           unnest(CAST(:source_record_ids AS uuid[])) as source_record_id,
           unnest(CAST(:latitudes AS numeric[])) as latitude,
           unnest(CAST(:longitudes AS numeric[])) as longitude,
           unnest(CAST(:precisions AS text[])) as precision,
           unnest(CAST(:methods AS text[])) as method
) as promote
cross join lateral (
    values ('location.latitude', promote.latitude::text),
           ('location.longitude', promote.longitude::text),
           ('location.precision', promote.precision),
           ('location.method', promote.method)
) as claim(attribute, value)
where nullif(claim.value, '') is not null
""")


def prefer_osm_locations(
    session: Session, *, dry_run: bool = True, limit: int | None = None
) -> dict[str, int]:
    """Promote an OSM point to current wherever one exists for a facility.

    With ``dry_run`` (the default) this only reports the rows that would change.
    The pass is idempotent: an OSM row that is already current is counted as
    ``already_current`` and left alone.
    """

    # The query is intentionally expressed in terms of the catalogued source
    # datasets. It avoids a second publication gate: the source record link is
    # the provenance for the OSM claim.
    candidates = (
        session.execute(text(OSM_LOCATION_SQL), {"prefix": OSM_DATASET_PREFIX + "%"})
        .mappings()
        .all()
    )
    if limit is not None:
        candidates = candidates[:limit]

    promoted = [row for row in candidates if row["current_id"] != row["location_id"]]
    stats = {
        "candidates": len(candidates),
        "promoted": len(promoted),
        "already_current": sum(1 for row in candidates if row["current_id"] == row["location_id"]),
        "no_current": sum(1 for row in promoted if row["current_id"] is None),
    }
    if dry_run or not promoted:
        return stats

    facility_ids = [row["facility_id"] for row in promoted]
    location_ids = [row["location_id"] for row in promoted]
    params: dict[str, Any] = {
        "facility_ids": facility_ids,
        "location_ids": location_ids,
        "source_record_ids": [row["source_record_id"] for row in promoted],
        "latitudes": [row["latitude"] for row in promoted],
        "longitudes": [row["longitude"] for row in promoted],
        "precisions": [row["precision"] for row in promoted],
        "methods": [row["method"] for row in promoted],
        "old_latitudes": [row["current_latitude"] for row in promoted],
        "old_longitudes": [row["current_longitude"] for row in promoted],
        "old_precisions": [row["current_precision"] for row in promoted],
        "today": date.today(),
        "change_type": CHANGE_TYPE,
        "changed_by": "system:osm-location-preference",
        "source_field": "osm_location_preference",
        "version": PREFERENCE_VERSION,
    }
    # Release the partial unique index before promoting, then insert the
    # provenance rows in set-based statements (one query per stage, not per row).
    session.execute(PROMOTE_CURRENT_SQL, params)
    session.execute(PROMOTE_OSM_SQL, params)
    session.execute(CHANGE_EVENT_SQL, params)
    session.execute(ASSERTION_SQL, params)
    session.commit()
    return stats
