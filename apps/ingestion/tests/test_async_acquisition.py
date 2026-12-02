"""Polite async acquisition: conditional short-circuit and per-host limits."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from philfacilities_ingest.acquisition.acquisition import (
    AcquisitionError,
    AsyncHttpAcquirer,
    FetchRequest,
)


def test_conditional_304_short_circuits() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["if-none-match"] == '"v1"'
        return httpx.Response(304, headers={"etag": '"v1"'})

    async def run() -> None:
        transport = httpx.MockTransport(handler)
        async with AsyncHttpAcquirer(transport=transport) as acquirer:
            result = await acquirer.fetch(
                "https://example.org/a", headers={"If-None-Match": '"v1"'}
            )
        assert result.not_modified
        assert result.content == b""
        assert result.etag == '"v1"'

    asyncio.run(run())


def test_per_host_semaphore_caps_concurrency() -> None:
    active = {"a.example": 0, "b.example": 0}
    peak = {"a.example": 0, "b.example": 0}

    async def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host or ""
        active[host] += 1
        peak[host] = max(peak[host], active[host])
        await asyncio.sleep(0.01)
        active[host] -= 1
        return httpx.Response(200, content=b"ok")

    async def run() -> None:
        async with AsyncHttpAcquirer(transport=httpx.MockTransport(handler), per_host=1) as client:
            results = await client.fetch_many(
                [
                    FetchRequest("https://a.example/1"),
                    FetchRequest("https://a.example/2"),
                    FetchRequest("https://b.example/1"),
                    FetchRequest("https://b.example/2"),
                ]
            )
        assert len(results) == 4
        assert all(result.content == b"ok" for result in results)

    asyncio.run(run())
    assert peak == {"a.example": 1, "b.example": 1}


def test_streamed_download_hashes_content() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"abc")

    async def run() -> None:
        async with AsyncHttpAcquirer(transport=httpx.MockTransport(handler)) as client:
            result = await client.fetch("https://example.org/file")
        assert result.sha256 == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

    asyncio.run(run())


def test_max_bytes_is_enforced_while_streaming() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"0123456789")

    async def run() -> None:
        async with AsyncHttpAcquirer(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(AcquisitionError, match="more than"):
                await client.fetch("https://example.org/big", max_bytes=4)

    asyncio.run(run())
