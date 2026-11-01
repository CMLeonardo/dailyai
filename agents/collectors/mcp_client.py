"""ToolClient backed by FastMCP clients (HTTP in compose, in-memory in tests)."""

import os
from collections.abc import AsyncIterator, Mapping
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

from fastmcp import Client

from agents.collectors.base import FEEDS, LINKEDIN, YOUTUBE

DEFAULT_URLS = {
    FEEDS: ("MCP_FEEDS_URL", "http://mcp-feeds:8000/mcp"),
    YOUTUBE: ("MCP_YOUTUBE_URL", "http://mcp-youtube:8000/mcp"),
    LINKEDIN: ("MCP_LINKEDIN_URL", "http://mcp-linkedin:8000/mcp"),
}
# LinkedIn search runs a Claude session with web search; the others are plain HTTP.
CALL_TIMEOUTS = {FEEDS: 90.0, YOUTUBE: 90.0, LINKEDIN: 360.0}


class FeedsResponseError(RuntimeError):
    pass


class McpToolClient:
    def __init__(self, client: Client[Any], timeout: float = 90.0) -> None:
        self._client = client
        self._timeout = timeout

    async def call(self, tool: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        result = await self._client.call_tool(tool, dict(arguments), timeout=self._timeout)
        if not isinstance(result.data, dict):
            raise FeedsResponseError(f"tool '{tool}' returned no structured data")
        return result.data


# Name kept for the feeds-only code paths and tests.
McpFeedsClient = McpToolClient


@asynccontextmanager
async def connect(target: Any = None, timeout: float = 90.0) -> AsyncIterator[McpToolClient]:
    """`target`: a URL (default: the feeds server) or a FastMCP server for in-memory use."""
    env, default = DEFAULT_URLS[FEEDS]
    client: Client[Any] = Client(target or os.environ.get(env) or default)
    async with client:
        yield McpToolClient(client, timeout)


class UnavailableServerError(RuntimeError):
    pass


class UnavailableClient:
    """Stands in for an MCP server that could not be reached: its sources fail, others run."""

    def __init__(self, name: str, reason: str) -> None:
        self._name, self._reason = name, reason

    async def call(self, tool: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        raise UnavailableServerError(f"MCP server '{self._name}' unavailable: {self._reason}")


@asynccontextmanager
async def connect_all() -> AsyncIterator[dict[str, McpToolClient | UnavailableClient]]:
    """One client per MCP server (feeds, youtube, linkedin), URLs from the environment.

    A server that can't be reached doesn't abort the run; only its sources fail.
    """
    async with AsyncExitStack() as stack:
        clients: dict[str, McpToolClient | UnavailableClient] = {}
        for name, (env, default) in DEFAULT_URLS.items():
            client: Client[Any] = Client(os.environ.get(env) or default)
            try:
                await stack.enter_async_context(client)
            except Exception as exc:  # connection errors vary by transport
                clients[name] = UnavailableClient(name, type(exc).__name__)
                continue
            clients[name] = McpToolClient(client, CALL_TIMEOUTS[name])
        yield clients
