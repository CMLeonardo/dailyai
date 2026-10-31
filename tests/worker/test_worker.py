import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from agents.orchestrator.main import run

REPO_ROOT = Path(__file__).resolve().parents[2]
FAKE_KEY = "sk-ant-test-should-never-be-logged"


def _run_worker(api_key: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "ANTHROPIC_API_KEY": api_key}
    return subprocess.run(
        [sys.executable, "-m", "agents.orchestrator.main"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


def test_refuses_to_start_with_anthropic_api_key() -> None:
    result = _run_worker(FAKE_KEY)
    output = result.stdout + result.stderr
    assert result.returncode == 1
    assert "refusing to start" in output
    assert FAKE_KEY not in output


def test_refuses_even_when_key_is_empty() -> None:
    result = _run_worker("")
    assert result.returncode == 1


def test_logs_ok_on_start(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    stop = threading.Event()
    stop.set()
    with caplog.at_level(logging.INFO, logger="dailyai.worker"):
        run(stop)
    assert "ok" in [r.getMessage() for r in caplog.records]
