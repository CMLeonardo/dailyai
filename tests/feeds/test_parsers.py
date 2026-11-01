import asyncio
from datetime import UTC, datetime

import httpx

from feeds_server import devto, hackernews
from feeds_server.rss import parse_feed
from feeds_server.text import extract_article, strip_html
from tests.feeds.helpers import fixture_bytes, make_fetcher, routes

SINCE = datetime(2026, 10, 30, tzinfo=UTC)


def test_rss_keeps_recent_entries_with_link_and_prefers_full_content() -> None:
    items = parse_feed(fixture_bytes("sample.rss"), since=SINCE, fmt="text", max_items=10)

    assert [i["title"] for i in items] == [
        "Agents in production & what we learned",
        "Only a summary here",
    ]
    first = items[0]
    assert first["author"] == "Ana Souza"
    assert first["published_at"] == "2026-10-31T12:00:00+00:00"
    assert first["text"] == "Full article body with many words. Second paragraph."
    assert items[1]["text"] == "Read the rest on the site."


def test_rss_respects_max_items_and_format() -> None:
    items = parse_feed(fixture_bytes("sample.rss"), since=SINCE, fmt="paper", max_items=1)
    assert len(items) == 1
    assert items[0]["format"] == "paper"


def test_atom_feed_is_supported() -> None:
    (item,) = parse_feed(fixture_bytes("sample.atom"), since=SINCE, fmt="text", max_items=5)
    assert item["url"] == "https://atom.example.com/adr"
    assert item["author"] == "M. Writer"
    assert item["text"] == "Atom content body."


def test_hackernews_filters_by_keyword_and_uses_discussion_for_text_posts() -> None:
    fetcher = make_fetcher(
        routes({hackernews.API_URL: httpx.Response(200, content=fixture_bytes("hn.json"))})
    )
    items = asyncio.run(
        hackernews.fetch_stories(
            fetcher, since=SINCE, min_score=100, keywords=["llm", "ai", "agents"], max_items=10
        )
    )

    assert [i["title"] for i in items] == [
        "Building reliable LLM agents",
        "Ask HN: How do you review AI-generated code?",
    ]
    ask = items[1]
    assert ask["url"] == "https://news.ycombinator.com/item?id=103"
    assert ask["text"] == "Curious how teams handle this."


def test_hackernews_sends_score_and_since_filters() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"hits": []})

    asyncio.run(
        hackernews.fetch_stories(
            make_fetcher(handler), since=SINCE, min_score=100, keywords=[], max_items=5
        )
    )
    filters = seen[0].url.params["numericFilters"]
    assert "points>=100" in filters
    assert f"created_at_i>{int(SINCE.timestamp())}" in filters


def test_devto_dedupes_across_tags_and_drops_old() -> None:
    fetcher = make_fetcher(
        routes({devto.API_URL: httpx.Response(200, content=fixture_bytes("devto.json"))})
    )
    items = asyncio.run(
        devto.fetch_articles(fetcher, tags=["ai", "agents"], since=SINCE, max_items=10)
    )
    assert [i["url"] for i in items] == ["https://dev.to/ana/evaluating-agents"]
    assert items[0]["author"] == "Ana"


def test_extract_article_keeps_body_and_drops_boilerplate() -> None:
    text = extract_article(fixture_bytes("article.html"), "https://blog.example.com/a")
    assert text is not None
    assert "boring engineering" in text
    assert "Privacy policy" not in text


def test_strip_html_unescapes_and_collapses_spaces() -> None:
    assert strip_html("<p>a&amp;b</p>\n\n<p>c</p>") == "a&b c"
