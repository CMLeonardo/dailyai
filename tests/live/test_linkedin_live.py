"""Real LinkedIn search through Claude (Sonnet + WebSearch). Spends Pro quota: -m live."""

import asyncio

import pytest

from agents.common.config import load_agents_config
from agents.common.secrets import MissingSecretError, read_oauth_token
from linkedin_server.search import search_articles


@pytest.mark.live
def test_live_linkedin_search_returns_only_pulse_urls() -> None:
    try:
        token = read_oauth_token()
    except MissingSecretError:
        pytest.skip("claude_code_oauth_token secret not available")
    stage = load_agents_config()["linkedin_search"]

    data = asyncio.run(
        search_articles(
            topics=["AI agents in production", "software architecture"],
            since_days=14,
            max_results=3,
            model=stage.model,
            max_turns=stage.max_turns,
            oauth_token=token,
        )
    )

    assert all(i["url"].startswith("https://www.linkedin.com/pulse/") for i in data["items"])
    assert data["usage"]["output_tokens"] > 0
