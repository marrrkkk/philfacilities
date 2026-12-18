"""The MCP adapter is served by the API process without a second service."""

from __future__ import annotations

from fastapi.testclient import TestClient
from philfacilities_api.main import app

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2026-07-28",
        "capabilities": {},
        "clientInfo": {"name": "mount-test", "version": "1.0"},
    },
}


def mounted_client() -> TestClient:
    # The default MCP Host allowlist accepts 127.0.0.1:*, so use that origin.
    return TestClient(app, base_url="http://127.0.0.1:8000")


def test_mcp_is_reachable_from_the_api_app():
    with mounted_client() as client:
        response = client.post("/mcp", json=INITIALIZE)
    assert response.status_code == 200, response.text
    assert response.json()["result"]["serverInfo"]["name"] == "philfacilities"


def test_mcp_without_trailing_slash_answers_directly():
    # Clients advertise POST /mcp (no trailing slash); many HTTP stacks do
    # not re-POST a body across a 307, so the mount must answer there
    # directly instead of redirecting to /mcp/.
    with mounted_client() as client:
        response = client.post("/mcp", json=INITIALIZE, follow_redirects=False)
    assert response.status_code == 200, response.text
    assert response.json()["result"]["serverInfo"]["name"] == "philfacilities"


def test_mcp_with_trailing_slash_answers_directly():
    with mounted_client() as client:
        response = client.post("/mcp/", json=INITIALIZE, follow_redirects=False)
    assert response.status_code == 200, response.text
    assert response.json()["result"]["serverInfo"]["name"] == "philfacilities"


def test_api_health_route_is_not_shadowed_by_the_mount():
    with mounted_client() as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["service"] == "philfacilities-api"


def test_unknown_path_keeps_the_api_error_envelope():
    with mounted_client() as client:
        response = client.get("/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_mounted_readyz_and_healthz_reach_the_child_app():
    # The child app registers /healthz and /readyz as custom routes; the
    # parent must forward them under /mcp or probes (and the publish
    # verifier's /mcp/readyz check) 404 at the API boundary. /readyz reports
    # 503 when its upstream API (127.0.0.1:8010 by default) is unreachable, so
    # accept the child's own "unavailable" there but never the API's 404 envelope.
    with mounted_client() as client:
        ready = client.get("/mcp/readyz")
        health = client.get("/mcp/healthz")
    assert ready.status_code in (200, 503), ready.text
    assert ready.json()["service"] == "philfacilities-mcp"
    assert health.status_code == 200, health.text
    assert health.json()["service"] == "philfacilities-mcp"


def test_mcp_host_validation_still_applies_when_mounted():
    with mounted_client() as client:
        response = client.post("/mcp", json=INITIALIZE, headers={"host": "evil.example"})
    assert response.status_code == 421
