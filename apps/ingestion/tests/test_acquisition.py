"""Shared acquisition: conditional short-circuit, hashing, and size limits."""

from __future__ import annotations

import httpx
import pytest
from philfacilities_ingest.acquisition.acquisition import AcquisitionError, HttpAcquirer


def test_conditional_304_short_circuits() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["if-none-match"] == '"v1"'
        return httpx.Response(304, headers={"etag": '"v1"'})

    with HttpAcquirer(transport=httpx.MockTransport(handler)) as acquirer:
        result = acquirer.fetch("https://example.org/a", headers={"If-None-Match": '"v1"'})
    assert result.not_modified
    assert result.content == b""
    assert result.etag == '"v1"'


def test_download_hashes_content() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"abc")

    with HttpAcquirer(transport=httpx.MockTransport(handler)) as client:
        result = client.fetch("https://example.org/file")
    assert result.sha256 == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_max_bytes_is_enforced() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"0123456789")

    with (
        HttpAcquirer(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(AcquisitionError, match="connector limit"),
    ):
        client.fetch("https://example.org/big", max_bytes=4)
