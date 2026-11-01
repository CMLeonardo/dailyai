"""One collector per source type, each backed by an MCP server."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime

from agents.collectors.base import (
    FEEDS,
    LINKEDIN,
    YOUTUBE,
    Clients,
    Collector,
    Item,
    StageUsage,
    ToolClient,
    item_from_raw,
)
from agents.common.config import StageConfig, load_agents_config
from agents.common.sources import SourceConfig

LINKEDIN_STAGE = "linkedin_search"


@dataclass
class RssCollector:
    source: SourceConfig
    feeds: ToolClient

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
    feeds: ToolClient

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
    feeds: ToolClient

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


@dataclass
class YouTubeCollector:
    source: SourceConfig
    youtube: ToolClient
    quota_units: int = 0

    async def fetch(self, since: datetime) -> list[Item]:
        data = await self.youtube.call(
            "list_channel_videos",
            {
                "channel_id": str(self.source.params["channel_id"]),
                "since": since.isoformat(),
                "max_items": self.source.max_items,
                "min_minutes": int(self.source.params.get("min_minutes", 3)),
            },
        )
        self.quota_units = int(data.get("quota_units") or 0)
        return [item_from_raw(raw, self.source) for raw in data["items"]]


@dataclass
class LinkedInCollector:
    source: SourceConfig
    linkedin: ToolClient
    stage: StageConfig | None = None
    usage: StageUsage | None = None

    async def fetch(self, since: datetime) -> list[Item]:
        stage = self.stage or load_agents_config()[LINKEDIN_STAGE]
        since_days = max(1, math.ceil((datetime.now(UTC) - since).total_seconds() / 86400))
        data = await self.linkedin.call(
            "search_linkedin_articles",
            {
                "topics": list(self.source.params["topics"]),
                "since_days": since_days,
                "max_results": min(self.source.max_items, stage.max_items or self.source.max_items),
                "model": stage.model,
                "max_turns": stage.max_turns,
            },
        )
        usage = data.get("usage") or {}
        self.usage = StageUsage(
            stage=LINKEDIN_STAGE,
            model=str(data.get("model") or stage.model),
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            cache_read_tokens=int(usage.get("cache_read_tokens") or 0),
            cache_creation_tokens=int(usage.get("cache_creation_tokens") or 0),
            cost_usd=data.get("cost_usd"),
        )
        return [item_from_raw(raw, self.source) for raw in data["items"]]


def build_collector(source: SourceConfig, clients: Clients) -> Collector:
    if source.type == "rss":
        return RssCollector(source=source, feeds=clients[FEEDS])
    if source.type == "hackernews":
        return HackerNewsCollector(source=source, feeds=clients[FEEDS])
    if source.type == "devto":
        return DevtoCollector(source=source, feeds=clients[FEEDS])
    if source.type == "youtube":
        return YouTubeCollector(source=source, youtube=clients[YOUTUBE])
    if source.type == "linkedin":
        return LinkedInCollector(source=source, linkedin=clients[LINKEDIN])
    raise ValueError(f"unknown source type: {source.type}")
