"""Check YouTube handles before adding them to config/sources.yaml (2 quota units each).

    python -m youtube_server.resolve @GOTO- @InfoQ

Prints one line per handle: handle, channel id, last upload date, title.
"""

import asyncio
import sys

import httpx

from youtube_server.api import YouTubeClient
from youtube_server.server import _api_key


async def _main(handles: list[str]) -> int:
    async with httpx.AsyncClient(timeout=15.0) as http:
        client = YouTubeClient(http, _api_key())
        for handle in handles:
            channel = await client.channel_by_handle(handle)
            if channel is None:
                print(f"{handle:24} NOT FOUND")
                continue
            last = await client.latest_upload(channel["uploads_playlist"]) or "-"
            print(f"{handle:24} {channel['channel_id']:26} {last[:10]:10} {channel['title']}")
        print(f"quota units used: {client.units}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
