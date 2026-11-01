import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastmcp.exceptions import ToolError

from agents.collectors.mcp_client import connect
from tests.feeds.helpers import fixture_bytes
from youtube_server import server
from youtube_server.api import API_URL, YouTubeClient, YouTubeError, duration_minutes

FAKE_KEY = "AIzaFAKEKEYFORTESTS000000000000000000"
SINCE = datetime(2026, 10, 30, tzinfo=UTC)
CHANNEL = "UCabcdefghijklmnop"


class Recorder:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path.endswith("/playlistItems"):
            return httpx.Response(200, content=fixture_bytes("yt_playlist.json"))
        if request.url.path.endswith("/videos"):
            return httpx.Response(200, content=fixture_bytes("yt_videos.json"))
        if request.url.path.endswith("/channels"):
            handle = request.url.params.get("forHandle")
            items = (
                [
                    {
                        "id": CHANNEL,
                        "snippet": {"title": "Sample Channel"},
                        "contentDetails": {"relatedPlaylists": {"uploads": "UUabcdefghijklmnop"}},
                    }
                ]
                if handle == "SampleChannel"
                else []
            )
            return httpx.Response(200, json={"items": items})
        return httpx.Response(404)


def _client(recorder: Recorder) -> YouTubeClient:
    return YouTubeClient(httpx.AsyncClient(transport=httpx.MockTransport(recorder)), FAKE_KEY)


@pytest.mark.parametrize(
    ("iso", "minutes"),
    [("PT45S", 1), ("PT3M", 3), ("PT3M1S", 4), ("PT1H2M5S", 63), ("P1DT1M", 1441), ("P0D", 0)],
)
def test_duration_minutes(iso: str, minutes: int) -> None:
    assert duration_minutes(iso) == minutes


def test_duration_rejects_garbage() -> None:
    with pytest.raises(YouTubeError):
        duration_minutes("1 hour")


def test_recent_videos_filters_shorts_lives_and_old_uploads() -> None:
    recorder = Recorder()
    client = _client(recorder)
    items = asyncio.run(client.recent_videos(CHANNEL, since=SINCE, max_items=10, min_minutes=3))

    assert [i["url"] for i in items] == ["https://www.youtube.com/watch?v=vidLong"]
    assert (items[0]["minutes"], items[0]["format"]) == (63, "video")
    assert client.units == 2  # playlistItems + videos, never search (100 units)
    videos_call = recorder.requests[1]
    assert videos_call.url.params["id"] == "vidLong,vidShort,vidLive"  # old one skipped


def test_api_key_goes_in_header_never_in_url() -> None:
    recorder = Recorder()
    asyncio.run(_client(recorder).recent_videos(CHANNEL, since=SINCE, max_items=5, min_minutes=3))
    for request in recorder.requests:
        assert request.headers["x-goog-api-key"] == FAKE_KEY
        assert FAKE_KEY not in str(request.url)


def test_uses_uploads_playlist_of_the_channel() -> None:
    recorder = Recorder()
    asyncio.run(_client(recorder).recent_videos(CHANNEL, since=SINCE, max_items=5, min_minutes=3))
    assert recorder.requests[0].url.params["playlistId"] == "UUabcdefghijklmnop"


def test_api_error_exposes_only_status_and_reason() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = {
            "error": {"message": f"bad key {FAKE_KEY}", "errors": [{"reason": "quotaExceeded"}]}
        }
        return httpx.Response(403, json=body)

    client = YouTubeClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)), FAKE_KEY)
    with pytest.raises(YouTubeError) as caught:
        asyncio.run(client.recent_videos(CHANNEL, since=SINCE, max_items=5, min_minutes=3))
    assert str(caught.value) == "YouTube API HTTP 403 quotaExceeded"


def test_channel_id_must_be_a_uc_id() -> None:
    with pytest.raises(YouTubeError, match="UC"):
        asyncio.run(
            _client(Recorder()).recent_videos("@handle", since=SINCE, max_items=5, min_minutes=3)
        )


@pytest.fixture
def mocked_server() -> Iterator[Recorder]:
    recorder = Recorder()
    server.set_client(_client(recorder))
    yield recorder
    server.set_client(None)


def _call(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    async def run() -> dict[str, Any]:
        async with connect(server.mcp) as client:
            return await client.call(tool, arguments)

    return asyncio.run(run())


@pytest.mark.usefixtures("mocked_server")
def test_list_channel_videos_tool_reports_quota() -> None:
    data = _call("list_channel_videos", {"channel_id": CHANNEL, "since": SINCE.isoformat()})
    assert len(data["items"]) == 1
    assert data["quota_units"] == 2


@pytest.mark.usefixtures("mocked_server")
def test_resolve_channel_tool() -> None:
    assert (
        _call("resolve_channel", {"handle": "@SampleChannel"})["channel"]["channel_id"] == CHANNEL
    )
    assert _call("resolve_channel", {"handle": "@Nobody"})["channel"] is None


def test_missing_key_secret_is_a_tool_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    server.set_client(None)
    monkeypatch.setenv("YOUTUBE_API_KEY_FILE", str(tmp_path / "absent"))
    with pytest.raises(ToolError, match="not available"):
        _call("list_channel_videos", {"channel_id": CHANNEL, "since": SINCE.isoformat()})


def test_url_contains_api_base() -> None:
    assert API_URL.startswith("https://www.googleapis.com/")
