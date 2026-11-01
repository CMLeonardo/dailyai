"""Typed loader for config/sources.yaml."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "sources.yaml"
SOURCE_TYPES = ("rss", "hackernews", "devto", "youtube", "linkedin")
FORMATS = ("text", "video", "paper")
_FIELDS = {
    "type",
    "name",
    "url",
    "language",
    "weight",
    "active",
    "max_items",
    "format",
    "fetch_page",
    "default_minutes",
    "params",
}
_REQUIRED_PARAMS = {
    "hackernews": {"min_score", "keywords"},
    "devto": {"tags"},
    "youtube": {"channel_id"},
    "linkedin": {"topics"},
}


class SourcesConfigError(ValueError):
    pass


@dataclass(frozen=True)
class SourceConfig:
    type: str
    name: str
    url: str
    language: str = "en"
    weight: float = 1.0
    active: bool = True
    max_items: int = 20
    format: str = "text"
    fetch_page: bool = True
    default_minutes: int | None = None
    params: dict[str, Any] = field(default_factory=dict)


def _validate(raw: dict[str, Any]) -> SourceConfig:
    name = raw.get("name", "?")
    unknown = raw.keys() - _FIELDS
    if unknown:
        raise SourcesConfigError(f"source '{name}': unknown keys {sorted(unknown)}")
    for key in ("type", "name", "url"):
        if not isinstance(raw.get(key), str) or not raw[key]:
            raise SourcesConfigError(f"source '{name}': '{key}' is required")
    if raw["type"] not in SOURCE_TYPES:
        raise SourcesConfigError(f"source '{name}': type must be one of {SOURCE_TYPES}")
    if not str(raw["url"]).startswith("https://"):
        raise SourcesConfigError(f"source '{name}': url must use https")
    if raw.get("format", "text") not in FORMATS:
        raise SourcesConfigError(f"source '{name}': format must be one of {FORMATS}")
    max_items = raw.get("max_items", 20)
    if isinstance(max_items, bool) or not isinstance(max_items, int) or max_items < 1:
        raise SourcesConfigError(f"source '{name}': max_items must be an integer >= 1")
    default_minutes = raw.get("default_minutes")
    if default_minutes is not None and (
        isinstance(default_minutes, bool) or not isinstance(default_minutes, int)
    ):
        raise SourcesConfigError(f"source '{name}': default_minutes must be an integer or null")
    params = raw.get("params") or {}
    missing = _REQUIRED_PARAMS.get(raw["type"], set()) - params.keys()
    if missing:
        raise SourcesConfigError(f"source '{name}': params missing {sorted(missing)}")
    return SourceConfig(**{**raw, "params": params})


def load_sources(path: str | Path | None = None) -> list[SourceConfig]:
    path = Path(path or os.environ.get("SOURCES_CONFIG") or DEFAULT_PATH)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data.get("sources"), list):
        raise SourcesConfigError("sources.yaml must have a top-level 'sources' list")
    defaults = data.get("defaults") or {}
    sources = [_validate({**defaults, **raw}) for raw in data["sources"]]
    names = [s.name for s in sources]
    duplicated = sorted({n for n in names if names.count(n) > 1})
    if duplicated:
        raise SourcesConfigError(f"duplicated source names: {duplicated}")
    return sources
