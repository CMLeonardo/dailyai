"""DailyAI feeds MCP server: RSS, Hacker News, dev.to and article text extraction.

Runs over streamable HTTP inside the compose network only (no published ports).
"""

import asyncio
import os
from datetime import datetime
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from starlette.requests import Request
from starlette.responses import JSONResponse

from feeds_server import devto, hackernews, rss
from feeds_server.fetch import FetchError, SafeFetcher, new_client
from feeds_server.text import extract_article

mcp = FastMCP(name="dailyai-feeds", mask_error_details=True)


class _State:
    fetcher: SafeFetcher | None = None


def get_fetcher() -> SafeFetcher:
    if _State.fetcher is None:
        _State.fetcher = SafeFetcher(client=new_client())
    return _State.fetcher


def set_fetcher(fetcher: SafeFetcher | None) -> None:
    """Test hook: inject a fetcher with a mock transport."""
    _State.fetcher = fetcher


def _since(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ToolError("since must be an ISO 8601 datetime") from exc
    if parsed.tzinfo is None:
        raise ToolError("since must include a timezone")
    return parsed


@mcp.tool(timeout=60.0)
async def fetch_rss(
    url: str, since: str, item_format: str = "text", max_items: int = 50
) -> dict[str, Any]:
    """Entries of an RSS/Atom feed published after `since`."""
    try:
        document = await get_fetcher().get(url)
    except FetchError as exc:
        raise ToolError(str(exc)) from exc
    items = rss.parse_feed(document, since=_since(since), fmt=item_format, max_items=max_items)
    return {"items": items}


@mcp.tool(timeout=60.0)
async def fetch_hackernews(
    since: str, min_score: int, keywords: list[str], max_items: int = 50
) -> dict[str, Any]:
    """Hacker News stories after `since` with at least `min_score` points matching a keyword."""
    try:
        items = await hackernews.fetch_stories(
            get_fetcher(),
            since=_since(since),
            min_score=min_score,
            keywords=keywords,
            max_items=max_items,
        )
    except FetchError as exc:
        raise ToolError(str(exc)) from exc
    return {"items": items}


@mcp.tool(timeout=60.0)
async def fetch_devto(tags: list[str], since: str, max_items: int = 50) -> dict[str, Any]:
    """Top dev.to articles of the last day for the given tags, published after `since`."""
    try:
        items = await devto.fetch_articles(
            get_fetcher(), tags=tags, since=_since(since), max_items=max_items
        )
    except FetchError as exc:
        raise ToolError(str(exc)) from exc
    return {"items": items}


@mcp.tool(timeout=30.0)
async def fetch_article_text(url: str) -> dict[str, Any]:
    """Main text of a public web page (navigation and boilerplate removed); null if not found."""
    try:
        document = await get_fetcher().get(url)
    except FetchError as exc:
        raise ToolError(str(exc)) from exc
    return {"text": await asyncio.to_thread(extract_article, document, url)}


@mcp.custom_route("/health", methods=["GET"])
async def health(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def main() -> None:
    import logging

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
