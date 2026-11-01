"""DailyAI LinkedIn search MCP server (LinkedIn Pulse articles via Claude WebSearch).

Runs over streamable HTTP inside the compose network only (no published ports).
Refuses to start when paid-API credentials are present (see ADR 0001).
"""

import logging
import os
import sys
from typing import Any

from claude_agent_sdk import ClaudeSDKError, ResultError
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from starlette.requests import Request
from starlette.responses import JSONResponse

from agents.common.auth import ForbiddenApiKeyError, ensure_no_api_billing
from agents.common.secrets import MissingSecretError, read_oauth_token
from linkedin_server.search import SearchError, search_articles

logger = logging.getLogger("dailyai.linkedin")

mcp = FastMCP(name="dailyai-linkedin-search", mask_error_details=True)


@mcp.tool(timeout=300.0)
async def search_linkedin_articles(
    topics: list[str], since_days: int, max_results: int, model: str, max_turns: int
) -> dict[str, Any]:
    """Recent LinkedIn Pulse articles about the topics (uses Claude Pro quota)."""
    if not model.startswith("claude-"):
        raise ToolError("model must be a Claude model id")
    if not 1 <= max_turns <= 10 or not 1 <= max_results <= 20 or not 1 <= since_days <= 30:
        raise ToolError("max_turns 1-10, max_results 1-20 and since_days 1-30")
    if not topics:
        raise ToolError("topics must not be empty")
    try:
        data = await search_articles(
            topics=topics,
            since_days=since_days,
            max_results=max_results,
            model=model,
            max_turns=max_turns,
            oauth_token=read_oauth_token(),
        )
        logger.info(
            "linkedin search: since_days=%s returned=%s dropped=%s",
            since_days,
            len(data["items"]),
            data["dropped"],
        )
        return data
    except (SearchError, MissingSecretError, ForbiddenApiKeyError) as exc:
        raise ToolError(str(exc)) from exc
    except ResultError as exc:
        # Structured fields only: messages and stderr may carry sensitive data.
        parts = [exc.terminal_reason or exc.subtype or "unknown"]
        if exc.api_error_status is not None:
            parts.append(str(exc.api_error_status))
        raise ToolError(f"Claude SDK error: ResultError:{':'.join(parts)}") from exc
    except ClaudeSDKError as exc:
        raise ToolError(f"Claude SDK error: {type(exc).__name__}") from exc


@mcp.custom_route("/health", methods=["GET"])
async def health(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def main() -> int:
    from api.log_masking import configure_logging

    configure_logging(
        os.environ.get("LOG_LEVEL") or "INFO",
        capture=("fastmcp", "mcp", "uvicorn", "uvicorn.error", "uvicorn.access"),
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        ensure_no_api_billing()
    except ForbiddenApiKeyError as exc:
        logger.error("%s", exc)
        return 1
    port = int(os.environ.get("PORT") or "8000")
    mcp.run(transport="http", host="0.0.0.0", port=port)  # noqa: S104 - compose network only
    return 0


if __name__ == "__main__":
    sys.exit(main())
