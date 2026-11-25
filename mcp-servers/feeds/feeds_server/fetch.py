"""HTTP fetching with SSRF protection, size limits, per-host pacing and 429 retries."""

import asyncio
import ipaddress
import socket
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

USER_AGENT = "dailyai-feeds/0.1 (personal reader; +https://github.com/CMLeonardo)"
MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
MAX_RETRY_AFTER = 60.0
DEFAULT_MIN_INTERVAL = 0.5
# Reddit allows only a handful of unauthenticated requests per minute (429 beyond that).
HOST_MIN_INTERVAL: Mapping[str, float] = {"www.reddit.com": 20.0, "reddit.com": 20.0}

Resolver = Callable[[str], Awaitable[list[str]]]


class FetchError(Exception):
    """Safe-to-show failure (no URLs with credentials, no response bodies)."""


async def system_resolver(host: str) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast


def peer_address(response: httpx.Response) -> str | None:
    """IP the connection actually went to (httpcore's network stream), if known."""
    stream = response.extensions.get("network_stream")
    if stream is None:
        return None
    addr = stream.get_extra_info("server_addr")
    return str(addr[0]) if addr else None


@dataclass
class SafeFetcher:
    client: httpx.AsyncClient
    resolver: Resolver = system_resolver
    max_bytes: int = MAX_BYTES
    host_min_interval: Mapping[str, float] = field(default_factory=lambda: dict(HOST_MIN_INTERVAL))
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    # The pre-check resolves DNS separately from the connection, so a rebinding DNS could
    # pass it and then connect to a private IP. The connected peer is checked too; a
    # response without a known peer is refused unless explicitly allowed (mock transports).
    require_peer_check: bool = True
    _last_request: dict[str, float] = field(default_factory=dict)
    _locks: dict[str, asyncio.Lock] = field(default_factory=dict)

    async def _check_url(self, url: str) -> str:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise FetchError("only http(s) URLs are allowed")
        if not parts.hostname:
            raise FetchError("URL has no host")
        if parts.username or parts.password:
            raise FetchError("URLs with credentials are not allowed")
        try:
            addresses = await self.resolver(parts.hostname)
        except OSError as exc:
            raise FetchError("could not resolve host") from exc
        if not addresses or not all(_is_public(a) for a in addresses):
            raise FetchError("host resolves to a non-public address")
        return parts.hostname

    def _check_peer(self, response: httpx.Response) -> None:
        peer = peer_address(response)
        if peer is None:
            if self.require_peer_check:
                raise FetchError("could not verify the connected address")
            return
        if not _is_public(peer):
            raise FetchError("connected to a non-public address")

    async def _pace(self, host: str) -> None:
        interval = self.host_min_interval.get(host, DEFAULT_MIN_INTERVAL)
        elapsed = time.monotonic() - self._last_request.get(host, float("-inf"))
        if elapsed < interval:
            await self.sleep(interval - elapsed)
        self._last_request[host] = time.monotonic()

    async def _read_limited(self, response: httpx.Response) -> bytes:
        chunks: list[bytes] = []
        total = 0
        async for chunk in response.aiter_bytes():
            total += len(chunk)
            if total > self.max_bytes:
                raise FetchError("response too large")
            chunks.append(chunk)
        return b"".join(chunks)

    async def get(self, url: str, params: Mapping[str, Any] | None = None) -> bytes:
        """GET with manual redirects (each hop re-checked) and one retry on 429/503."""
        current = str(httpx.URL(url, params=params)) if params else url
        retried = False
        for _ in range(MAX_REDIRECTS + 1):
            host = await self._check_url(current)
            lock = self._locks.setdefault(host, asyncio.Lock())
            async with lock:
                await self._pace(host)
                async with self.client.stream("GET", current) as response:
                    self._check_peer(response)
                    if response.is_redirect and "location" in response.headers:
                        current = urljoin(current, response.headers["location"])
                        continue
                    if response.status_code in (429, 503) and not retried:
                        retried = True
                        # Without Retry-After, wait at least the host pace (Reddit: 20 s).
                        delay = max(
                            _retry_after(response.headers.get("retry-after")),
                            min(self.host_min_interval.get(host, 0.0), MAX_RETRY_AFTER),
                        )
                        await self.sleep(delay)
                        continue
                    if response.status_code >= 400:
                        raise FetchError(f"HTTP {response.status_code} from {host}")
                    return await self._read_limited(response)
        raise FetchError("too many redirects")


def _retry_after(value: str | None) -> float:
    try:
        return min(max(float(value or 5), 0.0), MAX_RETRY_AFTER)
    except ValueError:
        return 5.0


def new_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(15.0, connect=5.0),
        follow_redirects=False,
        transport=transport,
    )
