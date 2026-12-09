#!/usr/bin/env bash
#
# Create a portable custom-format PostgreSQL/PostGIS dump plus a checksum and
# source manifest. The manifest is consumed by scripts/db_restore_verify.sh.
#
# Defaults target the local Docker Compose database. Override the PHILFACILITIES_DB_*
# variables (and PHILFACILITIES_COMPOSE_FILE) when using another Compose service.
set -euo pipefail

# shellcheck source=db_common.sh
source "$(dirname "${BASH_SOURCE[0]}")/db_common.sh"

DB_NAME="${PHILFACILITIES_DB_NAME:-philfacilities}"
TIMESTAMP="${PHILFACILITIES_BACKUP_TIMESTAMP:-$(date -u +%Y%m%dT%H%M%SZ)}"

psql_value() {
  compose exec -T "${DB_SERVICE}" psql \
    -U "${DB_USER}" -d "${DB_NAME}" -v ON_ERROR_STOP=1 -Atc "$1"
}

require_value() {
  local key="$1"
  local value="$2"
  if [[ -z "${value}" ]]; then
    echo "Backup failed: ${key} was empty." >&2
    exit 1
  fi
  printf '%s=%s\n' "${key}" "${value}"
}

mkdir -p "${BACKUP_DIR}"
umask 077

DUMP_FILE="${BACKUP_DIR}/philfacilities-${TIMESTAMP}.dump"
MANIFEST_FILE="${DUMP_FILE}.manifest.txt"
TOC_FILE="${DUMP_FILE}.toc.txt"
PARTIAL_FILE="${DUMP_FILE}.partial"

cleanup() {
  rm -f "${PARTIAL_FILE}"
}
trap cleanup EXIT

echo "→ Dumping ${DB_NAME} from Compose service ${DB_SERVICE}"
compose exec -T "${DB_SERVICE}" pg_dump \
  -U "${DB_USER}" -d "${DB_NAME}" \
  --format=custom --no-owner --no-privileges >"${PARTIAL_FILE}"
mv "${PARTIAL_FILE}" "${DUMP_FILE}"

echo "→ Verifying the dump archive and writing its table of contents"
compose exec -T "${DB_SERVICE}" pg_restore --list <"${DUMP_FILE}" >"${TOC_FILE}"
TOC_ENTRIES="$(grep -cve '^;' "${TOC_FILE}" || true)"
if [[ "${TOC_ENTRIES}" -eq 0 ]]; then
  echo "Backup failed: pg_restore --list found no archive entries." >&2
  exit 1
fi

SHA256="$(sha256sum "${DUMP_FILE}" | awk '{print $1}')"
BYTES="$(stat -c '%s' "${DUMP_FILE}")"
printf '%s  %s\n' "${SHA256}" "$(basename "${DUMP_FILE}")" >"${DUMP_FILE}.sha256"

{
  require_value format_version "1"
  require_value created_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  require_value source_database "${DB_NAME}"
  require_value dump_file "$(basename "${DUMP_FILE}")"
  require_value bytes "${BYTES}"
  require_value sha256 "${SHA256}"
  require_value toc_entries "${TOC_ENTRIES}"
  for entry in "${DB_MANIFEST_CHECKS[@]}"; do
    IFS='|' read -r key sql trim <<<"${entry}"
    if [[ "${trim}" == "newline" ]]; then
      value="$(psql_value "${sql}" | tr -d '\n')"
    else
      value="$(psql_value "${sql}" | tr -d '[:space:]')"
    fi
    require_value "${key}" "${value}"
  done
} >"${MANIFEST_FILE}"

echo "Backup complete."
echo "dump=${DUMP_FILE}"
echo "manifest=${MANIFEST_FILE}"
echo "sha256=${SHA256}"
echo "bytes=${BYTES}"
echo "toc_entries=${TOC_ENTRIES}"
