"""LinkedIn Pulse article search through Claude (Sonnet + WebSearch) on the Pro subscription.

Search results are untrusted: every URL is validated here, whatever the model returns.
"""

from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from agents.common.auth import ensure_no_api_billing

PROMPT_FILE = Path(__file__).resolve().parents[1] / "prompts" / "linkedin_search_v2.md"
if not PROMPT_FILE.exists():  # repo layout: agents/prompts/
    PROMPT_FILE = (
        Path(__file__).resolve().parents[3] / "agents" / "prompts" / "linkedin_search_v2.md"
    )

OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "articles": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "title": {"type": "string"},
                    "author": {"type": "string"},
                    "published_at": {"type": "string", "description": "YYYY-MM-DD if known"},
                    "summary": {"type": "string"},
                },
                "required": ["url", "title"],
            },
        }
    },
    "required": ["articles"],
}

QueryFn = Callable[..., AsyncIterator[Any]]


class SearchError(Exception):
    """Safe-to-show failure (SDK subtype / reason only)."""


def pulse_url(url: str) -> str | None:
    """Canonical https://www.linkedin.com/pulse/<slug> URL, or None if not a Pulse article."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not (host == "linkedin.com" or host.endswith(".linkedin.com")):
        return None
    if not parts.path.startswith("/pulse/") or len(parts.path.rstrip("/")) <= len("/pulse"):
        return None
    return urlunsplit(("https", "www.linkedin.com", parts.path.rstrip("/"), "", ""))


def _published(value: Any, oldest: date) -> tuple[str | None, bool]:
    """(ISO datetime or None, too_old)."""
    if not isinstance(value, str) or not value:
        return None, False
    try:
        day = date.fromisoformat(value[:10])
    except ValueError:
        return None, False
    return datetime(day.year, day.month, day.day, tzinfo=UTC).isoformat(), day < oldest


def build_prompt(topics: list[str], since_days: int, max_results: int) -> str:
    # Fixed instructions first (cache-friendly), variable request last.
    instructions = PROMPT_FILE.read_text(encoding="utf-8").strip()
    return (
        f"{instructions}\n\n"
        f"Request: find up to {max_results} articles, ideally published in the last "
        f"{since_days} days, about these topics: {'; '.join(topics)}."
    )


def build_options(model: str, max_turns: int, oauth_token: str) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=model,
        max_turns=max_turns,
        tools=["WebSearch"],
        allowed_tools=["WebSearch"],
        setting_sources=[],
        cwd="/tmp",  # noqa: S108 - read-only container; /tmp is the tmpfs scratch dir
        output_format={"type": "json_schema", "schema": OUTPUT_SCHEMA},
        env={
            "CLAUDE_CODE_OAUTH_TOKEN": oauth_token,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_AGENT_SDK_CLIENT_APP": "dailyai-linkedin-search",
        },
    )


async def search_articles(
    *,
    topics: list[str],
    since_days: int,
    max_results: int,
    model: str,
    max_turns: int,
    oauth_token: str,
    query_fn: QueryFn = query,
) -> dict[str, Any]:
    ensure_no_api_billing()
    result: ResultMessage | None = None
    async for message in query_fn(
        prompt=build_prompt(topics, since_days, max_results),
        options=build_options(model, max_turns, oauth_token),
    ):
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise SearchError("no result message")
    if result.is_error or not isinstance(result.structured_output, dict):
        raise SearchError(f"search failed: {result.subtype}")

    oldest = (datetime.now(UTC) - timedelta(days=since_days + 1)).date()
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    dropped = 0
    for article in result.structured_output.get("articles") or []:
        url = pulse_url(str(article.get("url", ""))) if isinstance(article, dict) else None
        title = str(article.get("title") or "").strip() if isinstance(article, dict) else ""
        if url is None or not title or url in seen:
            dropped += 1
            continue
        published, too_old = _published(article.get("published_at"), oldest)
        if too_old:
            dropped += 1
            continue
        seen.add(url)
        items.append(
            {
                "url": url,
                "title": title,
                "author": str(article.get("author") or "").strip() or None,
                "published_at": published,
                "text": str(article.get("summary") or ""),
                "format": "text",
            }
        )
    usage: dict[str, Any] = result.usage or {}
    return {
        "items": items[:max_results],
        "dropped": dropped,
        "model": model,
        "cost_usd": result.total_cost_usd,
        "usage": {
            "input_tokens": int(usage.get("input_tokens") or 0),
            "output_tokens": int(usage.get("output_tokens") or 0),
            "cache_read_tokens": int(usage.get("cache_read_input_tokens") or 0),
            "cache_creation_tokens": int(usage.get("cache_creation_input_tokens") or 0),
        },
    }
