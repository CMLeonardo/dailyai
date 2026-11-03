"""Test helpers: a SafeFetcher wired to an in-memory HTTP transport and a fake DNS."""

from collections.abc import Callable, Mapping
from pathlib import Path

import httpx

from feeds_server.fetch import SafeFetcher, new_client

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PUBLIC_IP = "93.184.216.34"


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class FakeDns:
    def __init__(self, overrides: Mapping[str, list[str]] | None = None) -> None:
        self.overrides = dict(overrides or {})

    async def __call__(self, host: str) -> list[str]:
        return self.overrides.get(host, [PUBLIC_IP])


class Sleeps:
    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def make_fetcher(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    dns: FakeDns | None = None,
    sleeps: Sleeps | None = None,
    max_bytes: int = 5 * 1024 * 1024,
    require_peer_check: bool = False,  # MockTransport has no network stream
) -> SafeFetcher:
    return SafeFetcher(
        client=new_client(httpx.MockTransport(handler)),
        resolver=dns or FakeDns(),
        max_bytes=max_bytes,
        host_min_interval={},
        sleep=sleeps or Sleeps(),
        require_peer_check=require_peer_check,
    )


def routes(table: Mapping[str, httpx.Response]) -> Callable[[httpx.Request], httpx.Response]:
    """Route by URL without query string; unknown URLs return 404."""

    def handler(request: httpx.Request) -> httpx.Response:
        key = str(request.url.copy_with(query=None))
        return table.get(key, httpx.Response(404))

    return handler


class FakeNetworkStream:
    """Mimics httpcore's network stream extension: reports the connected peer."""

    def __init__(self, address: str) -> None:
        self.address = address

    def get_extra_info(self, info: str) -> object:
        return (self.address, 443) if info == "server_addr" else None
