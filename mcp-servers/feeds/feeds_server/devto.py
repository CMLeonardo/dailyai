"""dev.to articles by tag (top of the last day), through the public API."""

import json
from datetime import datetime
from typing import Any

from feeds_server.fetch import SafeFetcher

API_URL = "https://dev.to/api/articles"


async def fetch_articles(
    fetcher: SafeFetcher, *, tags: list[str], since: datetime, max_items: int
) -> list[dict[str, Any]]:
    seen: set[int] = set()
    items: list[dict[str, Any]] = []
    for tag in tags:
        params = {"tag": tag, "top": 1, "per_page": 30}
        for article in json.loads(await fetcher.get(API_URL, params=params)):
            if article["id"] in seen:
                continue
            seen.add(article["id"])
            published = datetime.fromisoformat(article["published_at"].replace("Z", "+00:00"))
            if published < since:
                continue
            items.append(
                {
                    "url": article["url"],
                    "title": article["title"],
                    "author": (article.get("user") or {}).get("name"),
                    "published_at": published.isoformat(),
                    "text": article.get("description") or "",
                    "format": "text",
                    "extra": {"tags": article.get("tag_list", [])},
                }
            )
    items.sort(key=lambda i: i["published_at"], reverse=True)
    return items[:max_items]
