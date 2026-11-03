"""Typed loader for config/agents.yaml."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REQUIRED_STAGES = (
    "smoke",
    "triage",
    "summarizer",
    "complement_search",
    "linkedin_search",
    "curator",
    "opening",
)
_STAGE_KEYS = {"model", "max_turns", "max_items"}
_OPTIONAL_KEYS = {"batch_size"}
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "agents.yaml"


class AgentsConfigError(ValueError):
    pass


@dataclass(frozen=True)
class StageConfig:
    model: str
    max_turns: int
    max_items: int | None
    batch_size: int | None = None  # items per Claude call (batched stages)


def _positive_int(value: Any, field: str, stage: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise AgentsConfigError(f"stage '{stage}': '{field}' must be an integer >= 1")
    return value


def _parse_stage(name: str, raw: Any) -> StageConfig:
    if not isinstance(raw, dict):
        raise AgentsConfigError(f"stage '{name}' must be a mapping")
    missing = _STAGE_KEYS - raw.keys()
    unknown = raw.keys() - _STAGE_KEYS - _OPTIONAL_KEYS
    if missing:
        raise AgentsConfigError(f"stage '{name}' is missing: {', '.join(sorted(missing))}")
    if unknown:
        raise AgentsConfigError(f"stage '{name}' has unknown keys: {', '.join(sorted(unknown))}")
    model = raw["model"]
    if not isinstance(model, str) or not model.startswith("claude-"):
        raise AgentsConfigError(f"stage '{name}': 'model' must be a Claude model id")
    max_items = raw["max_items"]
    batch_size = raw.get("batch_size")
    return StageConfig(
        model=model,
        max_turns=_positive_int(raw["max_turns"], "max_turns", name),
        max_items=None if max_items is None else _positive_int(max_items, "max_items", name),
        batch_size=None if batch_size is None else _positive_int(batch_size, "batch_size", name),
    )


def load_agents_config(path: str | Path | None = None) -> dict[str, StageConfig]:
    path = Path(path or os.environ.get("AGENTS_CONFIG") or DEFAULT_PATH)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("stages"), dict):
        raise AgentsConfigError("agents.yaml must have a top-level 'stages' mapping")
    stages: dict[str, Any] = data["stages"]
    missing = [s for s in REQUIRED_STAGES if s not in stages]
    if missing:
        raise AgentsConfigError(f"agents.yaml is missing stages: {', '.join(missing)}")
    return {name: _parse_stage(name, raw) for name, raw in stages.items()}
