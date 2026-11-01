"""Hacker News stories through the Algolia search API, filtered by score and keywords."""

import json
import re
from datetime import UTC, datetime
from typing import Any

from feeds_server.fetch import SafeFetcher
from feeds_server.text import strip_html

API_URL = "https://hn.algolia.com/api/v1/search_by_date"
HN_ITEM_URL = "https://news.ycombinator.com/item?id={id}"


def keyword_pattern(keywords: list[str]) -> re.Pattern[str] | None:
    if not keywords:
        return None
    return re.compile(r"\b(" + "|".join(re.escape(k) for k in keywords) + r")\b", re.IGNORECASE)


async def fetch_stories(
    fetcher: SafeFetcher,
    *,
    since: datetime,
    min_score: int,
    keywords: list[str],
    max_items: int,
) -> list[dict[str, Any]]:
    params = {
        "tags": "story",
        "numericFilters": f"points>={min_score},created_at_i>{int(since.timestamp())}",
        "hitsPerPage": 100,
    }
    data = json.loads(await fetcher.get(API_URL, params=params))
    pattern = keyword_pattern(keywords)
    items: list[dict[str, Any]] = []
    for hit in data.get("hits", []):
        title = hit.get("title") or ""
        if not title or (pattern is not None and not pattern.search(title)):
            continue
        discussion = HN_ITEM_URL.format(id=hit["objectID"])
        created = datetime.fromtimestamp(int(hit["created_at_i"]), UTC)
        items.append(
            {
                "url": hit.get("url") or discussion,
                "title": title,
                "author": hit.get("author"),
                "published_at": created.isoformat(),
                "text": strip_html(hit.get("story_text") or ""),
                "format": "text",
                "extra": {"points": hit.get("points"), "discussion_url": discussion},
            }
        )
    items.sort(key=lambda i: i["extra"]["points"] or 0, reverse=True)
    return items[:max_items]
