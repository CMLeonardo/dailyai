"""Common collector interface: every source implements fetch(since) -> list[Item]."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from agents.common.sources import SourceConfig


@dataclass(frozen=True)
class Item:
    url: str
    title: str
    author: str | None
    published_at: datetime | None
    text: str
    format: str
    source_name: str
    extra: Mapping[str, Any] = field(default_factory=dict)


class FeedsClient(Protocol):
    """Calls a tool on the feeds MCP server and returns its structured result."""

    async def call(self, tool: str, arguments: Mapping[str, Any]) -> dict[str, Any]: ...


class Collector(Protocol):
    source: SourceConfig

    async def fetch(self, since: datetime) -> list[Item]: ...


def item_from_raw(raw: Mapping[str, Any], source: SourceConfig) -> Item:
    published = raw.get("published_at")
    return Item(
        url=str(raw["url"]),
        title=str(raw["title"])[:500],
        author=(str(raw["author"])[:200] if raw.get("author") else None),
        published_at=datetime.fromisoformat(published) if published else None,
        text=str(raw.get("text") or ""),
        format=str(raw.get("format") or source.format),
        source_name=source.name,
        extra=dict(raw.get("extra") or {}),
    )
