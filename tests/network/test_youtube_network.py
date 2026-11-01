"""Real YouTube API call (1 channel). Opt-in: pytest -m network. Needs the API key secret."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from agents.collectors.mcp_client import connect
from youtube_server import server

KEY_FILE = Path(os.environ.get("YOUTUBE_API_KEY_FILE") or "/run/secrets/youtube_api_key")


@pytest.mark.network
def test_real_channel_lookup_and_listing() -> None:
    if not KEY_FILE.exists() or not KEY_FILE.read_text(encoding="utf-8").strip():
        pytest.skip("youtube_api_key secret not available")

    async def run() -> tuple[dict[str, Any], dict[str, Any]]:
        server.set_client(None)
        async with connect(server.mcp) as client:
            resolved = await client.call("resolve_channel", {"handle": "@GOTO-"})
            channel = resolved["channel"]
            assert channel is not None
            since = (datetime.now(UTC) - timedelta(days=30)).isoformat()
            listed = await client.call(
                "list_channel_videos",
                {"channel_id": channel["channel_id"], "since": since, "max_items": 3},
            )
            return channel, listed

    channel, listed = asyncio.run(run())
    assert channel["channel_id"].startswith("UC")
    assert all(i["minutes"] >= 3 for i in listed["items"])
