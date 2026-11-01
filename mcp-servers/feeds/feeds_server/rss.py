"""RSS/Atom parsing (blogs, newsletters, Reddit, arXiv)."""

from calendar import timegm
from datetime import UTC, datetime
from typing import Any

import feedparser

from feeds_server.text import strip_html


def _entry_datetime(entry: Any) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    return datetime.fromtimestamp(timegm(parsed), UTC) if parsed else None


def _entry_text(entry: Any) -> str:
    contents = entry.get("content") or []
    content = max((c.get("value", "") for c in contents), key=len, default="")
    summary = entry.get("summary", "")
    return strip_html(content if len(content) >= len(summary) else summary)


def parse_feed(
    document: bytes, *, since: datetime, fmt: str, max_items: int
) -> list[dict[str, Any]]:
    feed = feedparser.parse(document)
    items: list[dict[str, Any]] = []
    for entry in feed.entries:
        published = _entry_datetime(entry)
        if published is not None and published < since:
            continue
        link, title = entry.get("link"), entry.get("title")
        if not link or not title:
            continue
        items.append(
            {
                "url": link,
                "title": strip_html(title),
                "author": entry.get("author") or None,
                "published_at": published.isoformat() if published else None,
                "text": _entry_text(entry),
                "format": fmt,
            }
        )
    items.sort(key=lambda i: i["published_at"] or "", reverse=True)
    return items[:max_items]
