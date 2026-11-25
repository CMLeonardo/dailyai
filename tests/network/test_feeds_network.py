"""Real requests to the configured sites. Opt-in: pytest -m network."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from agents.collectors.mcp_client import connect
from agents.collectors.sources import build_collector
from agents.common.sources import load_sources
from feeds_server import server

ONE_PER_TYPE = ("martin-fowler", "r-localllama", "hackernews", "devto")


@pytest.mark.network
@pytest.mark.parametrize("name", ONE_PER_TYPE)
def test_real_source_returns_items(name: str) -> None:
    source = {s.name: s for s in load_sources()}[name]
    since = datetime.now(UTC) - timedelta(days=7)

    async def run() -> list[Any]:
        server.set_fetcher(None)  # real HTTP client
        async with connect(server.mcp) as feeds:
            return await build_collector(source, {"feeds": feeds}).fetch(since)

    items = asyncio.run(run())
    assert items, f"{name} returned no items in the last 7 days"
    assert all(i.url.startswith("http") and i.title for i in items)
