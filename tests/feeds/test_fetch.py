import asyncio

import httpx
import pytest

from feeds_server.fetch import USER_AGENT, FetchError
from tests.feeds.helpers import FakeDns, FakeNetworkStream, Sleeps, make_fetcher


def test_sends_user_agent_and_returns_body() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"hello")

    body = asyncio.run(make_fetcher(handler).get("https://example.com/feed"))
    assert body == b"hello"
    assert seen[0].headers["user-agent"] == USER_AGENT


@pytest.mark.parametrize(
    "url", ["ftp://example.com/x", "file:///etc/passwd", "https://user:pw@example.com/"]
)
def test_rejects_unsafe_urls(url: str) -> None:
    fetcher = make_fetcher(lambda r: httpx.Response(200))
    with pytest.raises(FetchError):
        asyncio.run(fetcher.get(url))


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"])
def test_rejects_hosts_resolving_to_private_addresses(address: str) -> None:
    fetcher = make_fetcher(
        lambda r: httpx.Response(200), dns=FakeDns({"internal.example.com": [address]})
    )
    with pytest.raises(FetchError, match="non-public"):
        asyncio.run(fetcher.get("https://internal.example.com/"))


def test_redirect_to_private_host_is_blocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://db.internal/secret"})

    fetcher = make_fetcher(handler, dns=FakeDns({"db.internal": ["172.18.0.2"]}))
    with pytest.raises(FetchError, match="non-public"):
        asyncio.run(fetcher.get("https://example.com/start"))


def test_follows_public_redirect() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        return httpx.Response(200, content=b"moved")

    assert asyncio.run(make_fetcher(handler).get("https://example.com/old")) == b"moved"


def test_rejects_too_large_responses() -> None:
    fetcher = make_fetcher(lambda r: httpx.Response(200, content=b"x" * 2048), max_bytes=1024)
    with pytest.raises(FetchError, match="too large"):
        asyncio.run(fetcher.get("https://example.com/big"))


def test_retries_once_on_429_honoring_retry_after() -> None:
    responses = [
        httpx.Response(429, headers={"retry-after": "7"}),
        httpx.Response(200, content=b"ok"),
    ]
    sleeps = Sleeps()
    fetcher = make_fetcher(lambda r: responses.pop(0), sleeps=sleeps)
    assert asyncio.run(fetcher.get("https://www.reddit.com/r/x/.rss")) == b"ok"
    assert 7.0 in sleeps.calls


def test_gives_up_after_second_429() -> None:
    fetcher = make_fetcher(lambda r: httpx.Response(429, headers={"retry-after": "1"}))
    with pytest.raises(FetchError, match="HTTP 429"):
        asyncio.run(fetcher.get("https://www.reddit.com/r/x/.rss"))


def test_paces_requests_to_the_same_host() -> None:
    sleeps = Sleeps()
    fetcher = make_fetcher(lambda r: httpx.Response(200), sleeps=sleeps)
    fetcher.host_min_interval = {"www.reddit.com": 3.0}

    async def twice() -> None:
        await fetcher.get("https://www.reddit.com/r/a/.rss")
        await fetcher.get("https://www.reddit.com/r/b/.rss")

    asyncio.run(twice())
    assert sleeps.calls and sleeps.calls[0] > 2.5


def test_dns_rebinding_to_private_peer_is_blocked() -> None:
    # The pre-check saw a public IP, but the connection landed on a private one.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=b"secret", extensions={"network_stream": FakeNetworkStream("10.0.0.7")}
        )

    fetcher = make_fetcher(handler, require_peer_check=True)
    with pytest.raises(FetchError, match="connected to a non-public address"):
        asyncio.run(fetcher.get("https://rebind.example.com/"))


def test_public_peer_is_accepted() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=b"ok", extensions={"network_stream": FakeNetworkStream("93.184.216.34")}
        )

    assert (
        asyncio.run(make_fetcher(handler, require_peer_check=True).get("https://e.com/")) == b"ok"
    )


def test_unknown_peer_is_refused_by_default() -> None:
    fetcher = make_fetcher(lambda r: httpx.Response(200, content=b"x"), require_peer_check=True)
    with pytest.raises(FetchError, match="could not verify"):
        asyncio.run(fetcher.get("https://example.com/"))


def test_retry_without_retry_after_waits_at_least_the_host_pace() -> None:
    responses = [httpx.Response(429), httpx.Response(200, content=b"ok")]
    sleeps = Sleeps()
    fetcher = make_fetcher(lambda r: responses.pop(0), sleeps=sleeps)
    fetcher.host_min_interval = {"www.reddit.com": 20.0}
    assert asyncio.run(fetcher.get("https://www.reddit.com/r/x/.rss")) == b"ok"
    assert max(sleeps.calls) >= 20.0


def test_retry_after_is_capped_at_60_seconds() -> None:
    responses = [httpx.Response(429, headers={"retry-after": "3600"}), httpx.Response(200)]
    sleeps = Sleeps()
    fetcher = make_fetcher(lambda r: responses.pop(0), sleeps=sleeps)
    asyncio.run(fetcher.get("https://example.com/feed"))
    assert max(sleeps.calls) == 60.0
