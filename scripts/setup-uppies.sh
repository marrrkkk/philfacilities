#!/usr/bin/env bash
# First-run setup for the Uppies instance sharing the Heroku dyno:
# creates/logs into the admin account, mints an API token, creates the
# PhilFacilities status page and its three monitors, and sets the layout.
# Idempotent: existing page/monitors are reused.
#
# Required env: UPPIES_ADMIN_PASSWORD. Optional: UPPIES_URL (default
# https://api.philapi.org), UPPIES_ADMIN_USER (default admin).
set -euo pipefail
U=${UPPIES_URL:-https://api.philapi.org}
USER_NAME=${UPPIES_ADMIN_USER:-admin}
PASS=${UPPIES_ADMIN_PASSWORD:?set UPPIES_ADMIN_PASSWORD}
CJ=$(mktemp)

# First run only: creates the admin account (no-op once one exists).
curl -s -o /dev/null -X POST --data-urlencode "username=$USER_NAME" \
  --data-urlencode "password=$PASS" "$U/admin/setup" || true
curl -s -c "$CJ" -o /dev/null --data-urlencode "username=$USER_NAME" \
  --data-urlencode "password=$PASS" "$U/admin/login"
code=$(curl -s -b "$CJ" -o /dev/null -w '%{http_code}' "$U/overview")
[ "$code" = 200 ] || { echo "login failed (overview=$code)" >&2; exit 1; }

curl -s -b "$CJ" --data-urlencode name=pf-deploy --data-urlencode lifetime=365 \
  --data-urlencode permission=status_pages:read \
  --data-urlencode permission=status_pages:create \
  --data-urlencode permission=status_pages:update \
  --data-urlencode permission=monitors:read \
  --data-urlencode permission=monitors:create \
  --data-urlencode permission=monitors:update \
  "$U/admin/api-tokens" > /tmp/up-token.html
TOKEN=$(sed -n 's/.*<code>\([^<]*\)<\/code>.*/\1/p' /tmp/up-token.html | head -1)
[ -n "$TOKEN" ] || { echo "token creation failed" >&2; exit 1; }
echo "token acquired (${#TOKEN} chars)"
AUTH=(-H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json")
id_of() { grep -o '"id":"[0-9]*"' | head -1 | grep -o '[0-9]*'; }

PAGES=$(curl -s "${AUTH[@]}" "$U/api/v1/status-pages")
PID=$(echo "$PAGES" | python3 -c 'import json,sys
for p in json.load(sys.stdin).get("items",[]):
    if p.get("slug") == "philfacilities": print(p["id"])' 2>/dev/null || true)
if [ -z "${PID:-}" ]; then
  PID=$(curl -s "${AUTH[@]}" -d '{"name":"PhilFacilities","slug":"philfacilities"}' \
    "$U/api/v1/status-pages" | id_of)
fi
echo "page-id:$PID"
curl -s "${AUTH[@]}" -X PATCH \
  -d '{"timezone":"Asia/Manila","homepage_url":"https://philapi.org","navbar_link":"homepage"}' \
  "$U/api/v1/status-pages/$PID" >/dev/null

find_or_create_monitor() {
  local name=$1 target=$2 interval=$3 existing
  existing=$(curl -s "${AUTH[@]}" "$U/api/v1/monitors?limit=200" | python3 -c "
import json,sys
for m in json.load(sys.stdin).get('items',[]):
    if m.get('name') == '$name': print(m['id'])" 2>/dev/null || true)
  if [ -n "${existing:-}" ]; then echo "$existing"; return; fi
  curl -s "${AUTH[@]}" -d "{\"name\":\"$name\",\"kind\":\"http\",\"target\":\"$target\",\"interval_s\":$interval}" \
    "$U/api/v1/monitors" | id_of
}
M1=$(find_or_create_monitor Website https://philapi.org/facilities 120)
M2=$(find_or_create_monitor "API health" https://api.philapi.org/healthz 60)
M3=$(find_or_create_monitor MCP https://api.philapi.org/mcp/readyz 120)
echo "monitors:$M1,$M2,$M3"

curl -s "${AUTH[@]}" -X PUT \
  -d "{\"categories\":[\"PhilFacilities\"],\"monitors\":[{\"monitor_id\":\"$M1\",\"category\":\"PhilFacilities\"},{\"monitor_id\":\"$M2\",\"category\":\"PhilFacilities\"},{\"monitor_id\":\"$M3\",\"category\":\"PhilFacilities\"}]}" \
  "$U/api/v1/status-pages/$PID/layout" >/dev/null
echo "SETUP-DONE page=$PID monitors=$M1,$M2,$M3 url=$U/s/philfacilities"
