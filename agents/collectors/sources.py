"""One collector per source type, all backed by the feeds MCP server."""

from dataclasses import dataclass
from datetime import datetime

from agents.collectors.base import Collector, FeedsClient, Item, item_from_raw
from agents.common.sources import SourceConfig


@dataclass
class RssCollector:
    source: SourceConfig
    feeds: FeedsClient

    async def fetch(self, since: datetime) -> list[Item]:
        data = await self.feeds.call(
            "fetch_rss",
            {
                "url": self.source.url,
                "since": since.isoformat(),
                "item_format": self.source.format,
                "max_items": self.source.max_items,
            },
        )
        return [item_from_raw(raw, self.source) for raw in data["items"]]


@dataclass
class HackerNewsCollector:
    source: SourceConfig
    feeds: FeedsClient

    async def fetch(self, since: datetime) -> list[Item]:
        data = await self.feeds.call(
            "fetch_hackernews",
            {
                "since": since.isoformat(),
                "min_score": int(self.source.params["min_score"]),
                "keywords": list(self.source.params["keywords"]),
                "max_items": self.source.max_items,
            },
        )
        return [item_from_raw(raw, self.source) for raw in data["items"]]


@dataclass
class DevtoCollector:
    source: SourceConfig
    feeds: FeedsClient

    async def fetch(self, since: datetime) -> list[Item]:
        data = await self.feeds.call(
            "fetch_devto",
            {
                "tags": list(self.source.params["tags"]),
                "since": since.isoformat(),
                "max_items": self.source.max_items,
            },
        )
        return [item_from_raw(raw, self.source) for raw in data["items"]]


_COLLECTORS: dict[str, type[RssCollector] | type[HackerNewsCollector] | type[DevtoCollector]] = {
    "rss": RssCollector,
    "hackernews": HackerNewsCollector,
    "devto": DevtoCollector,
}


def build_collector(source: SourceConfig, feeds: FeedsClient) -> Collector:
    return _COLLECTORS[source.type](source=source, feeds=feeds)
