from __future__ import annotations

import hashlib
import json
from contextlib import asynccontextmanager
from copy import deepcopy

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from philfacilities_core.domain.taxonomy import FACILITY_CATEGORIES
from pydantic import TypeAdapter
from sqlalchemy import text

from . import __version__
from .api.intake import router as intake_router
from .api.router import api_router
from .config import get_settings
from .db import engine
from .examples import ERROR_EXAMPLES, SCHEMA_EXAMPLES
from .mcp_mount import mcp_lifespan, mount_mcp
from .middleware import (
    RateLimitMiddleware,
    RequestContextMiddleware,
    install_error_handlers,
)
from .schemas import ErrorBody

settings = get_settings()

CATEGORY_BREADTH = f"{len(FACILITY_CATEGORIES)} categories"

DESCRIPTION = f"""
PhilFacilities is an independent, source-linked registry of Philippine facilities
across {CATEGORY_BREADTH} (schools, health facilities, government offices, libraries,
public spaces, and others). This API exposes canonical facility records, original
source identifiers, dated domain observations, provenance, and measured quality
signals. Authoritative typed profiles exist mainly for schools and health facilities,
where rights-cleared official sources exist; other categories are largely
discovery-layer records served by the generic facility endpoints. Use
`/v1/taxonomy` for the authoritative category list and `/v1/statistics#by_category`
for published counts, and `/v1/fields` to see how populated each field is.

**Read the fields carefully.** `updated_at` is when PhilFacilities changed its canonical
record, not when an agency updated a source. Source publication dates, reference periods,
retrieval times, and processing times are separate fields on every source record.

The `/v1` data contract is read-only. The only write route is the opt-in
`POST /intake/corrections`, which records an anonymous suggestion in an internal
review queue; it never changes public data and is not part of `/v1`.

No authentication is required for the public read endpoints in this release. Only
records linked to a rights-cleared, publication-approved source release are exposed;
restricted, internal-only, quarantined, and blocked source records are excluded. Any
remaining synthetic demonstration records are labelled with `is_synthetic: true` and
must not be treated as official government records.
""".strip()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Mounted child apps do not inherit the parent's lifespan. Enter the MCP
    # app's lifespan here so its session manager and API client are started.
    # engine.dispose() is synchronous, so it is called in finally, not as an
    # async exit callback.
    async with mcp_lifespan():
        try:
            yield
        finally:
            engine.dispose()


app = FastAPI(
    title="PhilFacilities API",
    description=DESCRIPTION,
    version=__version__,
    lifespan=lifespan,
    # No bundled docs UI: interactive docs live in the website at /api/docs.
    # /openapi.json is served by a dedicated cached route below.
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    openapi_tags=[
        {"name": "facilities", "description": "Canonical facility search, detail, and provenance."},
        {"name": "schools", "description": "DepEd-linked school profiles and observations."},
        {
            "name": "health",
            "description": "Health facility profiles, licenses, and accreditations.",
        },
        {"name": "geography", "description": "Versioned PSA PSGC geography."},
        {"name": "sources", "description": "Datasets, releases, quality, changes, and downloads."},
        {"name": "taxonomy", "description": "Controlled facility vocabularies and display labels."},
        {
            "name": "intake",
            "description": "Opt-in anonymous correction suggestions (internal review queue only).",
        },
        {"name": "system", "description": "Service health."},
    ],
    contact={"name": "PhilFacilities", "url": "https://github.com/philfacilities"},
    license_info={"name": "Apache-2.0 (code only; data rights vary by source)"},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    # POST is needed only for the opt-in correction intake route; /v1 stays read-only.
    allow_methods=["GET", "HEAD", "OPTIONS", "POST"],
    allow_headers=["*"],
    expose_headers=[
        "ETag",
        "X-Request-ID",
        "X-Response-Time-Ms",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
    ],
)
app.add_middleware(RateLimitMiddleware, limit=settings.rate_limit_per_minute)
app.add_middleware(RequestContextMiddleware)
install_error_handlers(app)

app.include_router(api_router, prefix="/v1")
# Separate namespace: the public /v1 data contract remains read-only.
app.include_router(intake_router)

# FastAPI's inferred 422 schema (HTTPValidationError) does not match what the
# error handlers actually return. Publish the one flat ErrorBody shape on every
# error response so the generated client and the website docs match the runtime.
ERROR_RESPONSES = {
    "400": "Invalid filter or request parameter.",
    "404": "No publication-approved resource with that identifier.",
    "422": "One or more query parameters are invalid.",
    "429": "Too many requests. Retry after the current window.",
    "500": "An unexpected error occurred.",
}
_application_openapi = app.openapi

READING_NOTES = (
    "**Publication gate:** only rights-cleared, publication-approved records are "
    "returned. **Freshness:** `updated_at` is a PhilFacilities edit time, not an "
    "agency update time. **Coordinates:** WGS 84 and often approximate; read "
    "`location.precision` before presenting a point as a building. **Coverage:** "
    "`GET /v1/fields` reports how populated each field is (synthetic examples in "
    "the schemas are labelled and are not official records)."
)


def _openapi_with_error_responses():
    if app.openapi_schema is not None:
        return app.openapi_schema
    schema = _application_openapi()
    schemas = schema.setdefault("components", {}).setdefault("schemas", {})
    schemas["ErrorBody"] = TypeAdapter(ErrorBody).json_schema(
        ref_template="#/components/schemas/{model}"
    )
    # get_openapi() deep-cleans nulls from the whole document. Re-inject the
    # labelled examples so the null/empty-collection convention stays visible.
    for name, examples in SCHEMA_EXAMPLES.items():
        if name in schemas:
            schemas[name]["examples"] = deepcopy(examples)
    for path, path_item in schema["paths"].items():
        for operation in path_item.values():
            if not isinstance(operation, dict) or "responses" not in operation:
                continue
            # Read-side caveats (publication gate, /v1/fields) do not apply to the
            # intake write surface; it has its own endpoint description.
            if path.startswith("/v1/") or path == "/v1":
                existing_description = operation.get("description", "")
                operation["description"] = (
                    existing_description + "\n\n" + READING_NOTES
                    if existing_description
                    else READING_NOTES
                )
            for status, description in ERROR_RESPONSES.items():
                response = {
                    "description": description,
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/ErrorBody"},
                            "example": ERROR_EXAMPLES[status],
                        }
                    },
                }
                if status == "422":
                    operation["responses"][status] = response
                else:
                    operation["responses"].setdefault(status, response)
    app.openapi_schema = schema
    return schema


app.openapi = _openapi_with_error_responses

_openapi_cache: dict = {}


@app.get("/openapi.json", include_in_schema=False)
def openapi_json(request: Request):
    # The schema is static for the life of the process. Serialize it once
    # (the default route re-dumps ~228KB on every request) and serve it with
    # the same ETag/Cache-Control revalidation contract as conditional_json.
    if "body" not in _openapi_cache:
        body = json.dumps(
            _openapi_with_error_responses(), ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        _openapi_cache["body"] = body
        _openapi_cache["etag"] = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
    etag = _openapi_cache["etag"]
    headers = {"ETag": etag, "Cache-Control": "public, max-age=3600"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, content=b"", headers={**headers, "Content-Length": "0"})
    return Response(content=_openapi_cache["body"], media_type="application/json", headers=headers)


@app.get("/healthz", tags=["system"], summary="Service health")
def healthz():
    database = "ok"
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        database = "unavailable"
    status = "ok" if database == "ok" else "degraded"
    return {
        "status": status,
        "service": "philfacilities-api",
        "version": __version__,
        "database": database,
        "environment": settings.env,
    }


@app.get("/v1", tags=["system"], summary="API index")
def api_index():
    return {
        "name": "PhilFacilities API",
        "version": __version__,
        "documentation": "/docs",
        "openapi": "/openapi.json",
        "resources": {
            "facilities": "/v1/facilities",
            "within": "/v1/facilities/within",
            "nearby": "/v1/facilities/nearby",
            "schools": "/v1/schools",
            "health_facilities": "/v1/health-facilities",
            "accreditations": "/v1/accreditations",
            "geographies": "/v1/geographies",
            "sources": "/v1/sources",
            "quality": "/v1/quality/summary",
            "statistics": "/v1/statistics",
            # by_category already contains every taxonomy category; surface it
            # here instead of introducing a second, hard-coded category list.
            "category_counts": "/v1/statistics#by_category",
            "taxonomy": "/v1/taxonomy",
            "fields": "/v1/fields",
            "downloads": "/v1/downloads/facilities.csv",
        },
        "notice": (
            "Only publication-approved source records are exposed. Remaining synthetic "
            "records, if any, are labelled is_synthetic=true."
        ),
    }


# Last: the mount is a catch-all, so every route above keeps precedence.
mount_mcp(app)
