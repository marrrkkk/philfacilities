#!/usr/bin/env bash
#
# Shared configuration and manifest checks for the backup/restore scripts.
# Sourced by scripts/db_backup.sh and scripts/db_restore_verify.sh so the
# writer and verifier cannot drift apart on connection defaults or SQL.
# Both callers set -euo pipefail themselves before sourcing this file.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${PHILFACILITIES_COMPOSE_FILE:-${ROOT_DIR}/infra/compose.yaml}"
DB_SERVICE="${PHILFACILITIES_DB_SERVICE:-db}"
DB_USER="${PHILFACILITIES_DB_USER:-philfacilities}"
BACKUP_DIR="${PHILFACILITIES_BACKUP_DIR:-${ROOT_DIR}/var/backups}"

compose() {
  docker compose -f "${COMPOSE_FILE}" "$@"
}

# Ordered key|SQL|trim triples. "newline" keeps the spaces in PostGIS's
# version string in the manifest; "all" strips every whitespace character.
# The verifier strips whitespace from both sides before comparing.
DB_MANIFEST_CHECKS=(
  "postgres_version|show server_version;|all"
  "postgis_version|select postgis_version();|newline"
  "schemas|select count(*) from information_schema.schemata where schema_name in ('source','core','geo','school','health','quality','history');|all"
  "tables|select count(*) from pg_tables where schemaname in ('source','core','geo','school','health','quality','history');|all"
  "alembic_revision|select coalesce(max(version_num), 'none') from alembic_version;|all"
  "facilities|select count(*) from core.facilities;|all"
  "source_records|select count(*) from source.records;|all"
  "releases|select count(*) from source.releases;|all"
  "geographic_releases|select count(*) from geo.geographic_releases;|all"
  "administrative_units|select count(*) from geo.administrative_units;|all"
  "facility_locations|select count(*) from core.facility_locations;|all"
  "locations_with_geom|select count(*) from core.facility_locations where geom is not null;|all"
  "locations_srid_4326|select count(*) from core.facility_locations where geom is not null and ST_SRID(geom) = 4326;|all"
)
