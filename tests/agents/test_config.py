from pathlib import Path

import pytest

from agents.common.config import REQUIRED_STAGES, AgentsConfigError, load_agents_config


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "agents.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_repo_config_has_all_stages() -> None:
    config = load_agents_config()
    assert set(REQUIRED_STAGES) <= config.keys()
    assert config["smoke"].model == "claude-haiku-5-5"
    assert config["curator"].model == "claude-opus-5-5"


def test_missing_stage_is_rejected(tmp_path: Path) -> None:
    path = _write(
        tmp_path, "stages:\n  smoke: {model: claude-haiku-5-5, max_turns: 1, max_items: null}\n"
    )
    with pytest.raises(AgentsConfigError, match="missing stages"):
        load_agents_config(path)


@pytest.mark.parametrize(
    ("stage_body", "message"),
    [
        ("{model: claude-haiku-5-5, max_turns: 0, max_items: null}", "max_turns"),
        ("{model: gpt-4, max_turns: 1, max_items: null}", "Claude model id"),
        ("{model: claude-haiku-5-5, max_turns: 1}", "missing"),
        ("{model: claude-haiku-5-5, max_turns: 1, max_items: 1, extra: 1}", "unknown keys"),
    ],
)
def test_invalid_stage_is_rejected(tmp_path: Path, stage_body: str, message: str) -> None:
    stages = "\n".join(
        f"  {name}: {{model: claude-haiku-5-5, max_turns: 1, max_items: null}}"
        for name in REQUIRED_STAGES
        if name != "smoke"
    )
    path = _write(tmp_path, f"stages:\n  smoke: {stage_body}\n{stages}\n")
    with pytest.raises(AgentsConfigError, match=message):
        load_agents_config(path)


def test_batch_size_is_optional_and_validated(tmp_path: Path) -> None:
    config = load_agents_config()
    assert config["triage"].batch_size == 25
    assert config["smoke"].batch_size is None
    stages = "\n".join(
        f"  {name}: {{model: claude-haiku-5-5, max_turns: 1, max_items: null}}"
        for name in REQUIRED_STAGES
        if name != "smoke"
    )
    smoke = "  smoke: {model: claude-haiku-5-5, max_turns: 1, max_items: null, batch_size: 0}"
    path = _write(tmp_path, f"stages:\n{smoke}\n{stages}\n")
    with pytest.raises(AgentsConfigError, match="batch_size"):
        load_agents_config(path)
