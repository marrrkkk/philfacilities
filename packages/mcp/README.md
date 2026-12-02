# packages/mcp

Read-only MCP adapter over the public API. It has no database driver, no SQLAlchemy, and no second publication gate (ADR 0009).

## Entry points

- `philfacilities-mcp` (stdio)
- `philfacilities-mcp-http` (Streamable HTTP on port 8011)
- The API also hosts the HTTP transport at `/mcp` via `apps/api/philfacilities_api/mcp_mount.py`.

## Tests

`uv run pytest packages/mcp/tests -q`

## Rules

- Calls `/v1` over HTTP only; never imports `philfacilities_api`, `philfacilities_ingest`, or `philfacilities_core`.
