"""FeedsClient backed by a FastMCP client (HTTP in compose, in-memory in tests)."""

import os
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Any

from fastmcp import Client

DEFAULT_URL = "http://mcp-feeds:8000/mcp"
CALL_TIMEOUT = 90.0


class FeedsResponseError(RuntimeError):
    pass


class McpFeedsClient:
    def __init__(self, client: Client[Any]) -> None:
        self._client = client

    async def call(self, tool: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        result = await self._client.call_tool(tool, dict(arguments), timeout=CALL_TIMEOUT)
        if not isinstance(result.data, dict):
            raise FeedsResponseError(f"tool '{tool}' returned no structured data")
        return result.data


@asynccontextmanager
async def connect(target: Any = None) -> AsyncIterator[McpFeedsClient]:
    """`target`: a URL (default from MCP_FEEDS_URL) or a FastMCP server for in-memory use."""
    client: Client[Any] = Client(target or os.environ.get("MCP_FEEDS_URL") or DEFAULT_URL)
    async with client:
        yield McpFeedsClient(client)
