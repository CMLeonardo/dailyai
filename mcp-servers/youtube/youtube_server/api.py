"""YouTube Data API v3 client, built to spend as little daily quota as possible.

Costs (units): channels.list 1, playlistItems.list 1, videos.list 1. search.list (100) is
never used. The API key goes in the X-Goog-Api-Key header, never in the URL, so it can't
leak through request logs.
"""

import math
import re
from datetime import datetime
from typing import Any

import httpx

API_URL = "https://www.googleapis.com/youtube/v3"
WATCH_URL = "https://www.youtube.com/watch?v={id}"
_DURATION = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


class YouTubeError(Exception):
    """Safe-to-show API failure (status and Google's reason code only)."""


def duration_minutes(iso: str) -> int:
    """ISO 8601 duration (PT1H2M3S) -> whole minutes, rounded up."""
    match = _DURATION.match(iso or "")
    if not match:
        raise YouTubeError(f"unexpected duration format: {iso!r}")
    parts = {k: int(v or 0) for k, v in match.groupdict().items()}
    seconds = (
        parts["days"] * 86400 + parts["hours"] * 3600 + parts["minutes"] * 60 + parts["seconds"]
    )
    return math.ceil(seconds / 60)


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class YouTubeClient:
    def __init__(self, http: httpx.AsyncClient, api_key: str) -> None:
        self._http = http
        self._api_key = api_key
        self.units = 0

    async def _get(self, resource: str, params: dict[str, Any]) -> dict[str, Any]:
        response = await self._http.get(
            f"{API_URL}/{resource}", params=params, headers={"X-Goog-Api-Key": self._api_key}
        )
        self.units += 1
        if response.status_code >= 400:
            reason = ""
            try:
                errors = response.json().get("error", {}).get("errors", [])
                reason = errors[0].get("reason", "") if errors else ""
            except ValueError:
                pass
            raise YouTubeError(f"YouTube API HTTP {response.status_code} {reason}".strip())
        data: dict[str, Any] = response.json()
        return data

    async def channel_by_handle(self, handle: str) -> dict[str, Any] | None:
        data = await self._get(
            "channels", {"part": "id,snippet,contentDetails", "forHandle": handle.lstrip("@")}
        )
        items = data.get("items") or []
        if not items:
            return None
        channel = items[0]
        return {
            "channel_id": channel["id"],
            "title": channel["snippet"]["title"],
            "uploads_playlist": channel["contentDetails"]["relatedPlaylists"]["uploads"],
        }

    async def latest_upload(self, uploads_playlist: str) -> str | None:
        """Publication time (ISO) of the most recent upload, or None for an empty channel."""
        data = await self._get(
            "playlistItems",
            {"part": "contentDetails", "playlistId": uploads_playlist, "maxResults": 1},
        )
        items = data.get("items") or []
        published: str | None = (
            items[0]["contentDetails"].get("videoPublishedAt") if items else None
        )
        return published

    async def recent_videos(
        self, channel_id: str, *, since: datetime, max_items: int, min_minutes: int
    ) -> list[dict[str, Any]]:
        if not channel_id.startswith("UC"):
            raise YouTubeError("channel_id must start with UC")
        playlist = await self._get(
            "playlistItems",
            {
                "part": "contentDetails",
                "playlistId": "UU" + channel_id[2:],  # the channel's uploads playlist
                "maxResults": min(50, max(5, max_items * 2)),
            },
        )
        ids = [
            entry["contentDetails"]["videoId"]
            for entry in playlist.get("items", [])
            if entry.get("contentDetails", {}).get("videoPublishedAt")
            and _parse_time(entry["contentDetails"]["videoPublishedAt"]) >= since
        ]
        if not ids:
            return []
        videos = await self._get("videos", {"part": "snippet,contentDetails", "id": ",".join(ids)})
        items: list[dict[str, Any]] = []
        for video in videos.get("items", []):
            snippet = video["snippet"]
            if snippet.get("liveBroadcastContent", "none") != "none":
                continue  # live streams and premieres have no final duration yet
            minutes = duration_minutes(video["contentDetails"]["duration"])
            if minutes < min_minutes:
                continue  # Shorts and teasers
            items.append(
                {
                    "url": WATCH_URL.format(id=video["id"]),
                    "title": snippet["title"],
                    "author": snippet.get("channelTitle"),
                    "published_at": _parse_time(snippet["publishedAt"]).isoformat(),
                    "text": snippet.get("description") or "",
                    "format": "video",
                    "minutes": minutes,
                }
            )
        items.sort(key=lambda i: i["published_at"], reverse=True)
        return items[:max_items]
