# Hosting on Heroku + Cloudflare

> **Audience**: An operator deploying a public instance.
> **See also**: [Operations](../operations.md) · [MCP](../mcp.md) · [Data policy](../data-policy.md)
> **Status**: This is the deployment runbook. The repository changes it depends on are committed; the cloud resources are **not** created by the repository.

This runbook hosts the web app on **Cloudflare Workers** (the vinext build
of the Next.js app) and the FastAPI service, mounted MCP adapter, and
PostgreSQL/PostGIS on **Heroku**. Ingest stays on GitHub Actions. It fits
the GitHub Student Developer Pack's $13/month Heroku credit: one Basic dyno
(~$7) plus Heroku Postgres Essential-0 (~$5). The Worker runs on the free
Cloudflare plan of the account that owns `philapi.org`.

```text
Cloudflare Workers (free)
  web  ──HTTPS──▶  api.philfacilities.org (Heroku Basic dyno)
                    ├─ FastAPI /v1, /docs, /healthz
                    └─ mounted read-only MCP at /mcp
                    Heroku Postgres Essential-0 + PostGIS
GitHub Actions (free): source checks, approved refresh, discovery probes
Namecheap/Name.com: domain + first-year TLS
New Relic (Student Pack, free): monitoring
```

## 1. Repository prerequisites

Three files make this repository deployable with Heroku's Python buildpack:

- `.python-version`: Heroku's uv support requires it (`3.14` matches CI).
- `Procfile`: binds Heroku's `$PORT`; the API's `__main__.py` otherwise
  hardcodes 8000:
  ```text
  web: uvicorn philfacilities_api.main:app --host 0.0.0.0 --port $PORT
  ```
- `bin/post_compile`: the buildpack runs `uv sync --locked --no-default-groups`
  at the workspace root, which does not install uv **workspace members**. The
  API and MCP packages live in members, so the hook runs
  `uv sync --locked --all-packages --no-default-groups`.

The MCP adapter is mounted into the API app (see [MCP](../mcp.md) §3), so no
second dyno is needed. It still calls the public API over HTTP and holds no
database credentials.

The deployed app uses the `heroku-26` stack. Set it once with
`heroku stack:set heroku-26 -a <app>`; a stack change requires a redeploy before
it takes effect.

## 2. Heroku API, database, and MCP

Replace `<api-app>` with your app name and `<domain>` with your API hostname.

```bash
heroku login
heroku create <api-app> --region us
heroku git:remote -a <api-app>
heroku addons:create heroku-postgresql:essential-0 -a <api-app>
heroku pg:psql -a <api-app> -c 'CREATE EXTENSION IF NOT EXISTS postgis'
heroku pg:psql -a <api-app> -c 'CREATE EXTENSION IF NOT EXISTS pg_trgm'
```

Heroku supplies `DATABASE_URL` as `postgres://…`, but Alembic and the apps need
`postgresql+psycopg://…`. Convert it and set the config vars:

```bash
DB_URL=$(heroku config:get DATABASE_URL -a <api-app> \
  | sed -E 's#^postgres(ql)?://#postgresql+psycopg://#')
heroku config:set \
  PHILFACILITIES_DATABASE_URL="$DB_URL" \
  PHILFACILITIES_ENV=production \
  PHILFACILITIES_CORS_ORIGINS="https://<web-domain>" \
  PHILFACILITIES_API_BASE_URL="https://<api-domain>" \
  PHILFACILITIES_MCP_ALLOWED_HOSTS="<api-domain>,<api-domain>:*" \
  PHILFACILITIES_MCP_ALLOWED_ORIGINS="https://<web-domain>" \
  PHILFACILITIES_MCP_FORWARDED_ALLOW_IPS="127.0.0.1" \
  -a <api-app>
```

`PHILFACILITIES_API_BASE_URL` is the MCP adapter's upstream API origin. Using
the public origin keeps one round trip through the Heroku router and preserves
the "client of the public API" boundary. Host/Origin validation is always on;
a host not in `PHILFACILITIES_MCP_ALLOWED_HOSTS` gets `421 Misdirected Request`.

Deploy and migrate:

```bash
git push heroku main
heroku run -a <api-app> \
  'DATABASE_URL="$PHILFACILITIES_DATABASE_URL" alembic -c apps/api/alembic.ini upgrade head'
curl -s https://<api-domain>/healthz
```

### Uppies uptime monitoring (same dyno)

[Uppies](https://github.com/schmayterling/uppies) runs in the same web dyno,
behind Caddy (`bin/start-web.sh`, `Caddyfile`): `/s/*`, `/admin*`, `/overview`,
`/editor/*`, `/viewer/*`, `/auth/*`, `/push/*`, `/api/v1/*`, `/static/*` and a
few public assets route to Uppies on `127.0.0.1:8080`; everything else,
including `/healthz`, goes to uvicorn. Binaries are built in CI
(`deploy-heroku.yml` compiles Uppies from a pinned upstream commit and
downloads a checksum-verified Caddy, staging both into a runner-only commit
for the slug — they are never committed). Uppies uses the existing Postgres
(`-db-backend postgres`, `UPPIES_DATABASE_URL` derived from `DATABASE_URL` in
the start script); its tables land in `public`, outside the projection
schemas, so publish restores do not drop them. Watch DB size (checks at
60–120s intervals) and the 20-connection Essential-0 limit.

First setup: set the `UPPIES_ADMIN_PASSWORD` repository secret and re-run
the Heroku deploy workflow (its setup step is skipped when the secret is
unset), or run `scripts/setup-uppies.sh` manually with `UPPIES_URL` and
`UPPIES_ADMIN_PASSWORD` in the environment. It creates the admin account,
the `philfacilities` status page, and Website/API/MCP monitors. Then set the
`NEXT_PUBLIC_STATUS_URL` repository variable to
`https://<api-domain>/s/philfacilities` so the Cloudflare web build links
Status there. The Uppies admin UI is login-protected but internet-facing;
consider Cloudflare Access on `/admin*` at the zone level.

## 3. Load data with GitHub Actions

Never run ingest on the Heroku dyno: its filesystem is ephemeral. The workflow
in `.github/workflows/source-checks.yml` is already wired.

1. GitHub repo → **Settings → Secrets and variables → Actions → New repository
   secret** → `PHILFACILITIES_DATABASE_URL` = the same converted URL.
2. **Actions → Source monitoring → Run workflow** → tick **"Also refresh
   rights-cleared sources"**. This runs `apps/ingestion/scripts/refresh_approved_sources.sh`
   (PSGC, population, PhilHealth, NHFR, OSM health/education) idempotently
   through the publication gate.
3. Confirm with `curl -s https://<api-domain>/v1/statistics`.

The daily/weekly/monthly schedules then keep data fresh at no cost. To
preserve raw artifacts as [Ingestion](../ingestion.md) §5 requires, also add
`PHILFACILITIES_S3_*` secrets **and** add them to the workflow's `env:` block
(the workflow currently forwards only the database URL and alert webhook).

## 4. Cloudflare Worker web app

The website builds with [vinext](https://vinext.dev) (`build:vinext` in
`apps/website/package.json`) and deploys as the `philfacilities-web` Worker
declared in `apps/website/cloudflare.config.ts`. The Next.js build remains
the local development and e2e path (`pnpm dev`, `pnpm build`); production
serving is the Worker.

| Setting | Value |
|---|---|
| Worker name | `philfacilities-web` |
| Custom domain | `philapi.org` (declared under `domains` in `cloudflare.config.ts`) |
| API origin | `API_BASE_URL` plain-text binding in `cloudflare.config.ts` |
| Build | `pnpm --filter @philfacilities/website build:vinext` |

Deploy is GitHub Actions, mirroring the Heroku workflow:
[`.github/workflows/deploy-cloudflare.yml`](../../.github/workflows/deploy-cloudflare.yml)
runs on pushes to `main` that touch the website (and on manual dispatch). It
installs the workspace and runs `deploy:vinext` (which copies the MapLibre
worker into `public/vendor/` before `vinext-cloudflare deploy`; that file is
gitignored, so a fresh checkout does not have it and profile maps fail without
the step) with the
`CLOUDFLARE_API_TOKEN` repository secret (scoped token: Workers Scripts and
Routes Write on the account, DNS Write and Zone Read on the `philapi.org`
zone) and the `CLOUDFLARE_ACCOUNT_ID` repository variable, building with
`API_BASE_URL=https://api.philapi.org`. Merging to `main` is the deploy; do
not deploy from a workstation.

Manual deploys are an emergency fallback only: a signed-in
`pnpm --filter @philfacilities/website deploy:vinext` rebuilds and deploys
from the workstation. Set `API_BASE_URL` in the shell environment for
build-time rewrites when building locally.

Optional build-time variables (`NEXT_PUBLIC_*` values are inlined at build
time, so they must exist **before** the build and require a redeploy to
change). Add a licensed basemap before launch (see
[ADR 0006](../decisions/0006-basemap-provider.md)):

```text
NEXT_PUBLIC_MAP_TILE_URL=https://tiles.example.com/{z}/{x}/{y}.png
NEXT_PUBLIC_MAP_TILE_ATTRIBUTION=© Example Maps
NEXT_PUBLIC_MAP_TILE_MAXZOOM=20
```

Do not set `NEXT_PUBLIC_API_URL` for the Worker deployment: browser calls
use the same-origin proxy at `/facilities/api/*` (the `[...path]` route
handler), so no CORS entry is needed for the web origin.

## 5. Domains, TLS, and CORS

- **Web:** the Worker's `philapi.org` custom domain (declared in
  `cloudflare.config.ts`) lives in the same account as the zone, so DNS
  and TLS are automatic with `cf deploy`. The apex MX/TXT mail records are
  unaffected.
- **API:** `heroku domains:add <api-domain> -a <api-app>` and
  `heroku certs:auto:enable -a <api-app>`; add the CNAME at the registrar.
- **CORS last:** `PHILFACILITIES_CORS_ORIGINS` is a comma-separated **exact**
  list (`config.py` does no wildcard matching) for direct API clients. The
  hosted web app does not need an entry: browser calls go to the same-origin
  proxy at `/facilities/api/*`, and server components call the API directly
  from the Worker.
- The web CSP is generated per request in `apps/website/src/proxy.ts` from
  `API_BASE_URL` and `NEXT_PUBLIC_MAP_TILE_URL`; verify with
  `curl -sI https://philapi.org/facilities | grep -i content-security-policy`.

## 6. Verify end to end

```bash
curl -s https://<api-domain>/healthz                       # database: ok
curl -s https://<api-domain>/v1/statistics | jq
curl -s https://<api-domain>/mcp/readyz                    # mounted MCP readiness
curl -sI https://<web-domain> | grep -i content-security-policy
```

Then open the web app: the directory should list published facilities and the
map should load. Check the browser console for CSP or CORS errors.

## 7. Credit management

- Unused monthly credit **expires**; there is no rollover. Aim to use $12–13/mo.
- You need a card on file. It is charged only for usage above $13/mo.
- Paid **third-party** add-ons are not covered by the credit. Use the free
  New Relic Student Pack offer for monitoring; keep ingest on GitHub Actions.
- Check **Dashboard → Account → Billing → Current Usage** weekly and confirm
  the $13 credit line on each invoice.
- `heroku pg:info -a <api-app>` watches Essential-0's 1 GB limit. Upgrading to
  Essential-1 adds ~$4/mo beyond the credit.
- Set a reminder for month 22–23 of the 24-month program: after that, ~$12/mo
  goes to the card unless you migrate.

## 8. Known deviations from the operating guide

Record these in any launch review:

1. **Database roles.** `docs/operations.md` §4 asks for separate migration,
   ingest, and read-only API roles. Heroku Postgres Essential plans expose only
   the `owner` credential, so the API uses it. Separate roles require a
   production-tier plan (Standard-0, ~$50/mo).
2. **Raw store.** GitHub Actions writes raw releases to the runner's ephemeral
   `var/raw`; add S3-compatible storage as described in §3 before launch.
3. **`/mcp` rate limiting.** The API's per-IP limiter already wraps the mounted
   MCP endpoint, but a hosted MCP aggregates callers under one IP. An edge
   limit in front of `/mcp` is still a launch gate (see [MCP](../mcp.md) §7).

## 9. Live deployment values

| Item | Value |
|---|---|
| Heroku app | `philfacilities-api` (region `us`, stack `heroku-26`) |
| API URL | `https://api.philapi.org` (Heroku app `philfacilities-api`) |
| Cloudflare Worker | `philfacilities-web` (deployed by GitHub Actions) |
| Web URL | `https://philapi.org` |

Both services deploy **only from GitHub `main`**: the Worker from the bundle
the CI `web` job builds on `main`, and Heroku through
[`.github/workflows/deploy-heroku.yml`](../../.github/workflows/deploy-heroku.yml).
Never run `git push heroku` from a workstation with a large
local `.venv`: the CLI uploads source files and can exhaust memory. The
`HEROKU_API_KEY` repository secret expires 2026-12-22 and must be rotated.

Verified 2026-11-22: `/healthz` and `/mcp/readyz` return `ok`, the web page
renders with the nonce CSP, and `/v1/statistics` reports 229 274 published
facilities. The web app moved from Vercel to the Cloudflare Worker on
2026-12-13; `https://philapi.org/facilities` renders with the nonce CSP and
the same-origin `/facilities/api/*` proxy returns API JSON. The API moved to
`https://api.philapi.org` the same day, and the hosted projection was
refreshed to 248,411 public facilities (release
`public-20261212T204216Z`). The initial `Source monitoring` run published the approved sources
but exited non-zero: several PhilHealth loaders hit `ForeignKeyViolation` or
duplicate `release_facility_snapshot` errors, and one due-source check could not
reach Geofabrik. Those are data/ingestion signals, not deployment failures;
investigate before treating the load as complete.

### Free-tier quota constraint (important)

`heroku-postgresql:essential-0` is capped at **1 GB total** (including indexes
and TOAST). The first GitHub ingest run pushed the database to 1.31 GB and Heroku
flagged it as above limits. A full ingest writes ~4.5 GB of provenance
(assertions, source records, raw payloads), so it can never run on this plan.
The hosted database is therefore a **read-only public projection**, not an
ingestion target. The GitHub secret `PHILFACILITIES_DATABASE_URL` stays removed
so the scheduled `Source monitoring` workflow cannot refill the hosted database.

#### How updates reach Heroku

1. **Ingest locally.** Run the normal ingest CLI against the authoritative
   database on your machine. All releases, assertions, internal rows and raw
   payloads stay there.
2. **Build the projection.** `just publish` copies only public facilities,
   current locations, profiles, global lookups and a slim source-evidence layer
   into a scratch database, drops unused indexes, refreshes
   `stats.api_field_coverage`, vacuums, and writes a dump plus manifest under
   `var/publish/`. It never connects to Heroku.
3. **Deploy.** `scripts/publish_deploy.sh` uploads the dump and manifest as a
   GitHub release and triggers
   [`.github/workflows/publish-heroku.yml`](../../.github/workflows/publish-heroku.yml).
   The workflow verifies the checksum and migration revision, restores the
   projection, and runs `scripts/verify_public_projection.py` against the live
   API. If verification fails, re-run the workflow with the previous release tag.

#### Automatic publishing from the canonical machine

Steps 1–3 are chained by `scripts/auto_publish.sh` (`just auto-publish`):
`finalize-data --apply`, projection build, then `publish_deploy.sh`. The
script publishes only when `HEAD` differs from `var/publish/.auto-published-head`
(the last successful publish) or tracked `data/curated` inputs changed;
`--force` republishes regardless, `--dry-run` only reports. A failing step
aborts before the marker moves, so the next run retries. Ingest-only changes
that were never committed need `--force` — source runs already finalize
locally, and code/curated fixes arrive via commits, which move `HEAD`.

On every push to `main` touching data/ingestion paths, the
[Publish data to Heroku](../../.github/workflows/publish-data.yml) workflow
runs `scripts/auto_publish.sh` on the registered **self-hosted runner**
(label `philfacilities`) on the canonical machine — the canonical database
still never leaves that machine; the runner executes the same script and
only the finished dump is uploaded. Register the runner once:

```bash
just auto-publish-runner   # scripts/install-self-hosted-runner.sh (prompts for a token)
```

Jobs queue while the runner is offline and run when it returns. As a
fallback for pushes made from elsewhere, the scheduler installer below runs
the same script from Windows Task Scheduler:

```bash
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install-auto-publish.ps1
```

This registers the Windows task **PhilFacilities Auto Publish**, which runs
the script in WSL at 03:17/09:17/15:17/21:17 local time (log:
`var/reports/auto-publish.log`). Remove it with the same command plus
`-Unregister`. Prerequisites: the canonical database is reachable at
`PHILFACILITIES_DATABASE_URL` (default `localhost:54329/philfacilities`) and
`uv run` works in the WSL checkout. GitHub-hosted runners remain responsible
only for the code deploys and for restoring the published dump; they never
hold the canonical database.

The projection contains **229,274 public facilities** and their current
locations, profiles, slug aliases, functions/roles/services/contacts, agencies,
datasets, releases, population observations and geo lookups. It keeps slim
`source.records` (no raw payload) and `source.facility_source_links` (no evidence)
so detail pages and the publication gate work; the earlier 722 MB copy omitted
those tables and every facility detail request returned 404. It excludes
`attribute_assertions`, fusions, snapshots, change history, quality issues,
internal rows and non-current locations.

Earlier probes measured ~835-842 MB at 229k facilities; growth later breached
the cap (see the dated slimming note below for the current build). Heroku's dashboard `Data Size`
metric lags behind the actual size; verify with
`SELECT pg_database_size(current_database())` in a one-off dyno rather than
trusting `heroku pg:info` immediately after a restore.

This is a deliberate no-cost trade-off: directory, map, detail, profiles,
sources metadata, statistics and downloads work; field-level assertions remain
in the authoritative local database only.

#### Slimming (2026-12-20)

Growth pushed the hosted database to **1.18 GB / 1 GB (above limits)** at
216,657 public facilities. The builder now copies only what the hosted
API/MCP reads: facility source links from the newest published release per
dataset (639,456 of 947,285 rows — the set the evidence loader and
publication gate surface; records referenced by current locations and
profiles are kept regardless of release age), no `geo.osm_admin_boundaries`
rows (ingest-only geometry), empty `source.records.raw_record_hash`, nulled
link `reviewed_by`, and nulled `stats.population_observations.source_record_id`
(which drops the 134,748 records only population rows referenced). The index
trim list was also corrected: several entries named indexes that do not exist
(silent no-ops), leaving the plain 23 MB `facility_locations` geom index and
the index on the nulled `source_entity_id` column in every publish. The
resulting dump is 118 MB (was 232 MB on 2026-12-18) and the scratch database
measures 856 MB, leaving ~140 MB of headroom on Essential-0. During the same
rebuild the nationwide polygon pass (`finalize-data --only
psgc_polygon_validation`) resolved every pointed local location to its
containing PSA/COD-AB barangay, so hosted geography matches the map pins.

#### First hosted publish (verified 2026-11-22)

The projection was built from the authoritative local database with
`just publish` (199 MB dump, 229,274 public facilities, 720,104 slim records,
585,356 links), published as GitHub release
[`public-20261122`](https://github.com/marrrkkk/philfacilities/releases/tag/public-20261122),
and installed by
[workflow run 45036469147](https://github.com/marrrkkk/philfacilities/actions/runs/45036469147).
The workflow verified the checksum and the `0026_api_field_coverage_mv`
revision, restored with the PostgreSQL 18 client, and passed the API check.
Live verification: `/healthz`, `/v1/statistics`, a facility detail by id and
slug, `/v1/facilities/{id}?include=sources` (source_count 4), `/v1/fields` and
`/mcp/readyz` all returned 200; `/v1/statistics` reports 229,274; the web
detail page renders the facility name. A Heroku backup (`b001`) was captured
before the restore as a rollback point.
