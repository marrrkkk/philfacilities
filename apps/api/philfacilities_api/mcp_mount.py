"""Serve the read-only MCP adapter from the public API process.

Co-locating the adapter saves a second always-on dyno, but it does not change
its boundary: the MCP app still calls the public API over HTTP, holds no
database credentials, and has no independent rights logic. The API's CORS,
rate-limit, and request-context middleware continue to wrap it.

Starlette does not run a mounted child app's lifespan with the parent's, so
the API lifespan enters the MCP app's lifespan explicitly. The MCP session
manager also refuses to run twice on the same instance, so a fresh MCP app is
built for each lifespan and a small ASGI proxy keeps the mounted route pointing
at the current one.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from philfacilities_mcp.http import create_http_app
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send


class MountedMCP:
    """ASGI proxy that forwards to the MCP app of the active lifespan."""

    def __init__(self) -> None:
        self.current: Starlette | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Clients POST to /mcp and /mcp/ and the routes below forward the
        # full path; the child app only serves "/". Normalize both spellings
        # to "/" so neither needs a redirect (many MCP HTTP stacks fail to
        # re-POST a body across a 307).
        if scope.get("type") == "http" and scope.get("path") in ("", "/mcp", "/mcp/"):
            scope = {**scope, "path": "/"}
            if scope.get("raw_path"):
                scope["raw_path"] = scope["raw_path"].rstrip(b"/") + b"/"
        elif scope.get("type") == "http" and scope.get("path") in (
            "/mcp/healthz",
            "/mcp/readyz",
        ):
            # The child app registers these as custom routes at its root;
            # strip the /mcp prefix so they resolve there.
            child_path = scope["path"].removeprefix("/mcp")
            scope = {**scope, "path": child_path}
            if scope.get("raw_path"):
                scope["raw_path"] = child_path.encode()
        if self.current is None:
            response = JSONResponse(
                {"status": "unavailable", "service": "philfacilities-mcp"},
                status_code=503,
            )
            await response(scope, receive, send)
            return
        await self.current(scope, receive, send)


mounted_mcp = MountedMCP()


@asynccontextmanager
async def mcp_lifespan() -> AsyncIterator[None]:
    """Build the MCP app, run its lifespan, and expose it to the mount."""
    # The parent mounts at /mcp, so the child's own route must be /.
    app = create_http_app(streamable_http_path="/")
    async with app.router.lifespan_context(app):
        mounted_mcp.current = app
        try:
            yield
        finally:
            mounted_mcp.current = None


async def _delegate_to_mcp(request: Request) -> Response:
    """Forward a FastAPI request to the mounted MCP ASGI app.

    Buffered on purpose: the mounted transport is stateless JSON-RPC
    (one JSON reply per POST, no event stream), so collecting the body
    does not change its semantics.
    """
    captured: dict = {}

    async def send(message) -> None:
        if message["type"] == "http.response.start":
            captured["status"] = message["status"]
            captured["headers"] = message.get("headers", [])
        elif message["type"] == "http.response.body":
            captured["body"] = captured.get("body", b"") + message.get("body", b"")

    await mounted_mcp(request.scope, request.receive, send)
    headers = {
        key.decode("latin-1"): value.decode("latin-1")
        for key, value in captured.get("headers", [])
        if key.lower() != b"content-length"
    }
    return Response(
        content=captured.get("body", b""),
        status_code=captured.get("status", 503),
        headers=headers,
    )


def mount_mcp(app: FastAPI) -> None:
    """Serve MCP at /mcp (and /mcp/), plus the child's /healthz and /readyz
    probes under /mcp/healthz and /mcp/readyz, so every other unmatched path
    keeps the API's normal 404 error envelope.

    Explicit routes instead of ``app.mount("/mcp", ...)``: a Mount
    307-redirects the bare ``/mcp`` path to ``/mcp/`` before the child
    app runs, and many MCP HTTP clients do not re-POST a body across
    that redirect. The documented URL must answer directly.
    """
    for path in ("/mcp", "/mcp/"):
        app.add_api_route(
            path,
            _delegate_to_mcp,
            methods=["GET", "POST", "DELETE"],
            include_in_schema=False,
        )
    for path in ("/mcp/healthz", "/mcp/readyz"):
        app.add_api_route(
            path,
            _delegate_to_mcp,
            methods=["GET"],
            include_in_schema=False,
        )


__all__ = ["mcp_lifespan", "mount_mcp", "mounted_mcp"]
