"""Common collector interface: every source implements fetch(since) -> list[Item]."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from agents.common.sources import FORMATS, SourceConfig
from agents.common.usage import StageUsage as StageUsage  # re-export for collectors


@dataclass(frozen=True)
class Item:
    url: str
    title: str
    author: str | None
    published_at: datetime | None
    text: str
    format: str
    source_name: str
    # Known duration (videos); text items get an estimate in the pipeline.
    minutes: int | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)


class ToolClient(Protocol):
    """Calls a tool on one MCP server and returns its structured result."""

    async def call(self, tool: str, arguments: Mapping[str, Any]) -> dict[str, Any]: ...


# Backwards-compatible name used by the feeds collectors and tests.
FeedsClient = ToolClient

# MCP servers the pipeline talks to, by name.
FEEDS, YOUTUBE, LINKEDIN = "feeds", "youtube", "linkedin"
Clients = Mapping[str, ToolClient]


class Collector(Protocol):
    source: SourceConfig

    async def fetch(self, since: datetime) -> list[Item]: ...


def item_from_raw(raw: Mapping[str, Any], source: SourceConfig) -> Item:
    published = raw.get("published_at")
    minutes = raw.get("minutes")
    return Item(
        url=str(raw["url"]),
        title=str(raw["title"])[:500],
        author=(str(raw["author"])[:200] if raw.get("author") else None),
        published_at=datetime.fromisoformat(published) if published else None,
        text=str(raw.get("text") or ""),
        format=raw["format"] if raw.get("format") in FORMATS else source.format,
        source_name=source.name,
        minutes=int(minutes)
        if isinstance(minutes, int) and not isinstance(minutes, bool)
        else None,
        extra=dict(raw.get("extra") or {}),
    )


def items_from_raw(raws: Any, source: SourceConfig) -> list[Item]:
    """Items from an MCP tool result; malformed entries are skipped, not fatal."""
    items: list[Item] = []
    for raw in raws if isinstance(raws, list) else []:
        try:
            items.append(item_from_raw(raw, source))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return items
