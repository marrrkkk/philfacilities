#!/usr/bin/env bash
#
# Automatic data publishing for the canonical (local) database.
#
# Chains the manual Heroku publish steps (docs/operations/hosting-heroku-cloudflare.md):
#   1. philfacilities-ingest finalize-data --apply   (curated corrections, PSGC
#      fill, OSM spatial fill, PSA/COD-AB polygon validation, identity, fusion)
#   2. scripts/build_public_projection.py           (just publish)
#   3. scripts/publish_deploy.sh                    (GitHub release + dispatch
#      the publish-heroku workflow, which restores the dump on Heroku)
#
# The publish only runs when HEAD moved since the last successful publish
# (marker: var/publish/.auto-published-head) or tracked curated inputs changed;
# otherwise it exits 0 without touching the database or Heroku. Any failing
# step aborts before the marker is written, so the next scheduled run retries.
#
# Usage: scripts/auto_publish.sh [--force] [--dry-run]
#   --force    publish even when HEAD matches the marker (e.g. ingest-only
#              data changes that were never committed)
#   --dry-run  report what would run; change nothing
#
# Intended caller: scripts/install-auto-publish.ps1 (Windows scheduled task in
# WSL) or cron. Requires a working `uv run` in this checkout and
# PHILFACILITIES_DATABASE_URL reaching the canonical database (default:
# postgresql+psycopg://philfacilities:philfacilities@localhost:54329/philfacilities).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

FORCE=0
DRY_RUN=0
for arg in "$@"; do
  case "${arg}" in
    --force) FORCE=1 ;;
    --dry-run) DRY_RUN=1 ;;
    *) echo "unknown argument: ${arg}" >&2; exit 2 ;;
  esac
done

mkdir -p var/publish var/reports
exec > >(tee -a var/reports/auto-publish.log) 2>&1
log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

# One run at a time (scheduled runs must not pile up behind a slow publish).
exec 9>var/publish/.auto-publish.lock
if ! flock -n 9; then
  log "another auto-publish run is active; skipping"
  exit 0
fi

# The /mnt/c checkout's .venv can be a broken WSL artefact; fall back to the
# managed environment this machine already syncs when the repo venv is unusable.
if [[ ! -x .venv/bin/python && -d "$HOME/.venvs/philfacilities" ]]; then
  export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-$HOME/.venvs/philfacilities}"
fi
export PHILFACILITIES_DATABASE_URL="${PHILFACILITIES_DATABASE_URL:-postgresql+psycopg://philfacilities:philfacilities@localhost:${PHILFACILITIES_DB_PORT:-54329}/philfacilities}"
export DATABASE_URL="${DATABASE_URL:-$PHILFACILITIES_DATABASE_URL}"

MARKER="var/publish/.auto-published-head"
HEAD_SHA="$(git rev-parse HEAD)"
LAST_SHA="$(cat "${MARKER}" 2>/dev/null || true)"
CURATED_DIRTY=""
if [[ -n "$(git status --porcelain -- data/curated)" ]]; then
  CURATED_DIRTY="yes"
fi

if [[ "${FORCE}" -eq 0 && "${HEAD_SHA}" == "${LAST_SHA}" && -z "${CURATED_DIRTY}" ]]; then
  log "HEAD ${HEAD_SHA} already published; nothing to do (use --force to republish)"
  exit 0
fi

log "publishing data changes at ${HEAD_SHA} (last published: ${LAST_SHA:-none}${CURATED_DIRTY:+, curated inputs changed})"
if [[ "${DRY_RUN}" -eq 1 ]]; then
  log "[dry-run] uv run philfacilities-ingest finalize-data --apply"
  log "[dry-run] uv run python scripts/build_public_projection.py"
  log "[dry-run] scripts/publish_deploy.sh"
  exit 0
fi

log "step 1/3: finalize-data --apply"
uv run philfacilities-ingest finalize-data --apply

log "step 2/3: build public projection"
uv run python scripts/build_public_projection.py

log "step 3/3: publish projection to Heroku"
scripts/publish_deploy.sh

printf '%s' "${HEAD_SHA}" >"${MARKER}"
log "done: ${HEAD_SHA} published (marker ${MARKER} updated)"
