"""DailyAI YouTube MCP server: recent videos of curated channels, with real duration.

Runs over streamable HTTP inside the compose network only (no published ports).
"""

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from starlette.requests import Request
from starlette.responses import JSONResponse

from youtube_server.api import YouTubeClient, YouTubeError

DEFAULT_KEY_FILE = "/run/secrets/youtube_api_key"
logger = logging.getLogger("dailyai.youtube")

mcp = FastMCP(name="dailyai-youtube", mask_error_details=True)


class _State:
    client: YouTubeClient | None = None


def _api_key() -> str:
    path = Path(os.environ.get("YOUTUBE_API_KEY_FILE") or DEFAULT_KEY_FILE)
    try:
        key = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ToolError("YouTube API key secret is not available") from exc
    if not key:
        raise ToolError("YouTube API key secret is empty")
    return key


def get_client() -> YouTubeClient:
    if _State.client is None:
        _State.client = YouTubeClient(httpx.AsyncClient(timeout=15.0), _api_key())
    return _State.client


def set_client(client: YouTubeClient | None) -> None:
    """Test hook: inject a client with a mock transport."""
    _State.client = client


def _since(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ToolError("since must be an ISO 8601 datetime") from exc
    if parsed.tzinfo is None:
        raise ToolError("since must include a timezone")
    return parsed


@mcp.tool(timeout=60.0)
async def list_channel_videos(
    channel_id: str, since: str, max_items: int = 10, min_minutes: int = 3
) -> dict[str, Any]:
    """Videos uploaded by a channel after `since` (no Shorts, lives or premieres)."""
    client = get_client()
    before = client.units
    try:
        items = await client.recent_videos(
            channel_id, since=_since(since), max_items=max_items, min_minutes=min_minutes
        )
    except (YouTubeError, httpx.HTTPError) as exc:
        raise ToolError(str(exc) if isinstance(exc, YouTubeError) else type(exc).__name__) from exc
    return {"items": items, "quota_units": client.units - before}


@mcp.tool(timeout=30.0)
async def resolve_channel(handle: str) -> dict[str, Any]:
    """Channel id, title and uploads playlist for a @handle (1 quota unit)."""
    try:
        channel = await get_client().channel_by_handle(handle)
    except (YouTubeError, httpx.HTTPError) as exc:
        raise ToolError(str(exc) if isinstance(exc, YouTubeError) else type(exc).__name__) from exc
    return {"channel": channel}


@mcp.custom_route("/health", methods=["GET"])
async def health(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def main() -> None:
    from api.log_masking import configure_logging

    configure_logging(
        os.environ.get("LOG_LEVEL") or "INFO",
        capture=("fastmcp", "mcp", "uvicorn", "uvicorn.error", "uvicorn.access"),
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    port = int(os.environ.get("PORT") or "8000")
    mcp.run(transport="http", host="0.0.0.0", port=port)  # noqa: S104 - compose network only


if __name__ == "__main__":
    main()
