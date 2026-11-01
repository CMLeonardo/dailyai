"""Client -> server round trips through FastMCP's in-memory transport."""

import asyncio
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastmcp.exceptions import ToolError

from agents.collectors.mcp_client import connect
from feeds_server import server
from tests.feeds.helpers import fixture_bytes, make_fetcher, routes

FEED_URL = "https://blog.example.com/feed"
ARTICLE_URL = "https://blog.example.com/agents-in-production"


@pytest.fixture(autouse=True)
def mocked_fetcher() -> Iterator[None]:
    server.set_fetcher(
        make_fetcher(
            routes(
                {
                    FEED_URL: httpx.Response(200, content=fixture_bytes("sample.rss")),
                    ARTICLE_URL: httpx.Response(200, content=fixture_bytes("article.html")),
                }
            )
        )
    )
    yield
    server.set_fetcher(None)


def _call(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    async def run() -> dict[str, Any]:
        async with connect(server.mcp) as feeds:
            return await feeds.call(tool, arguments)

    return asyncio.run(run())


def test_fetch_rss_tool_returns_items() -> None:
    data = _call("fetch_rss", {"url": FEED_URL, "since": "2026-10-30T00:00:00+00:00"})
    assert data["items"][0]["title"] == "Agents in production & what we learned"


def test_fetch_article_text_tool() -> None:
    data = _call("fetch_article_text", {"url": ARTICLE_URL})
    assert "boring engineering" in data["text"]


def test_fetch_errors_become_tool_errors_without_details_leaking() -> None:
    with pytest.raises(ToolError, match="HTTP 404"):
        _call(
            "fetch_rss",
            {"url": "https://blog.example.com/missing", "since": "2026-10-30T00:00:00+00:00"},
        )


def test_naive_since_is_rejected() -> None:
    with pytest.raises(ToolError, match="timezone"):
        _call("fetch_rss", {"url": FEED_URL, "since": "2026-10-30T00:00:00"})
