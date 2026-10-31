"""Real call to Claude on the Pro subscription. Spends quota: run only with `-m live`."""

import asyncio
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from agents.common.config import load_agents_config
from agents.common.secrets import MissingSecretError, read_oauth_token
from agents.orchestrator.smoke import run_smoke


@pytest.mark.live
def test_live_smoke_with_pro_token(sqlite_session_factory: Callable[[], Session]) -> None:
    try:
        token = read_oauth_token()
    except MissingSecretError:
        pytest.skip("claude_code_oauth_token secret not available")
    stage = load_agents_config()["smoke"]

    run = asyncio.run(run_smoke(sqlite_session_factory, stage=stage, oauth_token=token))

    assert run.status == "success", run.error
    assert run.output_tokens > 0
