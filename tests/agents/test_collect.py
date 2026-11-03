import asyncio
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.collectors.base import FEEDS, Clients, Collector, Item, StageUsage
from agents.common.sources import SourceConfig
from agents.orchestrator.collect import collect
from api.models import AgentRun, ContentItem, Source

SINCE = datetime(2026, 10, 30, tzinfo=UTC)
LONG_TEXT = "word " * 460  # 460 words -> 2 minutes


class FakeFeeds:
    """Only serves fetch_article_text; collectors are faked separately."""

    def __init__(self, pages: Mapping[str, str | None] | None = None) -> None:
        self.pages = dict(pages or {})
        self.calls: list[str] = []

    async def call(self, tool: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        assert tool == "fetch_article_text"
        url = str(arguments["url"])
        self.calls.append(url)
        if url not in self.pages:
            raise RuntimeError("page unavailable")
        return {"text": self.pages[url]}


def _item(url: str, title: str, text: str = LONG_TEXT, source: str = "blog") -> Item:
    return Item(
        url=url,
        title=title,
        author=None,
        published_at=datetime(2026, 10, 31, tzinfo=UTC),
        text=text,
        format="text",
        source_name=source,
    )


class FakeCollector:
    def __init__(self, source: SourceConfig, items: list[Item] | Exception) -> None:
        self.source = source
        self._items = items

    async def fetch(self, since: datetime) -> list[Item]:
        if isinstance(self._items, Exception):
            raise self._items
        return self._items


def _factory(
    plan: Mapping[str, list[Item] | Exception],
) -> Callable[[SourceConfig, Clients], Collector]:
    return lambda cfg, _clients: FakeCollector(cfg, plan[cfg.name])


def _cfg(name: str, **kwargs: Any) -> SourceConfig:
    return SourceConfig(type="rss", name=name, url=f"https://{name}.example.com/feed", **kwargs)


def _run(
    factory: Callable[[], Session],
    configs: list[SourceConfig],
    plan: Mapping[str, list[Item] | Exception],
    feeds: FakeFeeds | None = None,
    page_limit: int = 10,
) -> Any:
    return asyncio.run(
        collect(
            factory,
            {FEEDS: feeds or FakeFeeds()},
            configs,
            SINCE,
            page_limit=page_limit,
            collector_factory=_factory(plan),
        )
    )


def test_failing_source_does_not_stop_the_others(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    configs = [_cfg("broken"), _cfg("blog")]
    plan: dict[str, list[Item] | Exception] = {
        "broken": RuntimeError("HTTP 500"),
        "blog": [_item("https://blog.example.com/a", "A")],
    }

    report = _run(sqlite_session_factory, configs, plan)

    assert report.failed == ["broken"]
    assert report.stored == 1
    with sqlite_session_factory() as session:
        run = session.get(AgentRun, report.run_id)
        assert run is not None
        assert (run.stage, run.status, run.error) == ("collect", "success", "failed:broken")


def test_all_sources_failing_marks_the_run_as_error(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    report = _run(sqlite_session_factory, [_cfg("broken")], {"broken": RuntimeError("down")})
    with sqlite_session_factory() as session:
        run = session.get(AgentRun, report.run_id)
        assert run is not None and run.status == "error"


def test_duplicates_are_skipped_in_batch_and_across_runs(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    configs = [_cfg("blog"), _cfg("other")]
    plan: dict[str, list[Item] | Exception] = {
        "blog": [
            _item("https://blog.example.com/a?utm_source=rss", "Post A"),
            _item("https://blog.example.com/a", "Post A again"),  # same canonical URL
        ],
        "other": [_item("https://mirror.example.com/a-copy", "post a!")],  # same title
    }
    first = _run(sqlite_session_factory, configs, plan)
    second = _run(sqlite_session_factory, configs, plan)

    assert first.stored == 1
    assert sum(s.duplicates for s in first.sources) == 2
    assert second.stored == 0
    with sqlite_session_factory() as session:
        assert len(session.scalars(select(ContentItem)).all()) == 1


def test_page_is_fetched_only_for_short_text(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    feeds = FakeFeeds({"https://blog.example.com/short": LONG_TEXT})
    plan: dict[str, list[Item] | Exception] = {
        "blog": [
            _item("https://blog.example.com/long", "Long"),
            _item("https://blog.example.com/short", "Short", text="teaser only"),
        ]
    }
    _run(sqlite_session_factory, [_cfg("blog")], plan, feeds=feeds)

    assert feeds.calls == ["https://blog.example.com/short"]
    with sqlite_session_factory() as session:
        minutes = {i.title: i.minutes for i in session.scalars(select(ContentItem))}
    assert minutes == {"Long": 2, "Short": 2}


def test_minutes_unknown_when_page_fails_or_budget_runs_out(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    plan: dict[str, list[Item] | Exception] = {
        "blog": [
            _item("https://blog.example.com/x", "X", text="teaser"),
            _item("https://blog.example.com/y", "Y", text="teaser"),
        ]
    }
    feeds = FakeFeeds()  # every page fails
    report = _run(sqlite_session_factory, [_cfg("blog")], plan, feeds=feeds, page_limit=1)

    assert report.pages_fetched == 1
    with sqlite_session_factory() as session:
        assert {i.minutes for i in session.scalars(select(ContentItem))} == {None}


def test_default_minutes_and_no_page_fetch_rules(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    configs = [
        _cfg("arxiv", format="paper", fetch_page=False, default_minutes=30),
        _cfg("reddit", fetch_page=False),
    ]
    plan: dict[str, list[Item] | Exception] = {
        "arxiv": [_item("https://arxiv.example.com/abs/1", "Paper", text="abstract")],
        "reddit": [_item("https://reddit.example.com/r/x/1", "Thread", text="short post")],
    }
    feeds = FakeFeeds()
    _run(sqlite_session_factory, configs, plan, feeds=feeds)

    assert feeds.calls == []
    with sqlite_session_factory() as session:
        minutes = {i.title: i.minutes for i in session.scalars(select(ContentItem))}
    assert minutes == {"Paper": 30, "Thread": 1}


def test_sources_are_synced_and_removed_ones_deactivated(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    _run(sqlite_session_factory, [_cfg("blog"), _cfg("old")], {"blog": [], "old": []})
    _run(sqlite_session_factory, [_cfg("blog", weight=2.0)], {"blog": []})
    with sqlite_session_factory() as session:
        rows = {s.name: s for s in session.scalars(select(Source))}
    assert rows["blog"].weight == 2.0 and rows["blog"].active
    assert rows["old"].active is False


def test_old_title_is_not_a_duplicate_after_window(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    _run(
        sqlite_session_factory,
        [_cfg("blog")],
        {"blog": [_item("https://blog.example.com/w1", "Weekly thread")]},
    )
    with sqlite_session_factory() as session:
        item = session.scalars(select(ContentItem)).one()
        item.collected_at = datetime.now(UTC) - timedelta(days=31)
        session.commit()
    report = _run(
        sqlite_session_factory,
        [_cfg("blog")],
        {"blog": [_item("https://blog.example.com/w2", "Weekly thread")]},
    )
    assert report.stored == 1


@pytest.mark.integration
def test_collect_persists_in_postgres(pg_session_factory: Callable[[], Session]) -> None:
    report = _run(
        pg_session_factory, [_cfg("blog")], {"blog": [_item("https://blog.example.com/pg", "PG")]}
    )
    assert report.stored == 1
    with pg_session_factory() as session:
        stored = session.scalars(
            select(ContentItem).where(ContentItem.canonical_url == "https://blog.example.com/pg")
        ).one()
        assert stored.minutes == 2


def test_known_video_duration_is_used_without_fetching_pages(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    video = Item(
        url="https://www.youtube.com/watch?v=abc",
        title="Talk",
        author="Channel",
        published_at=datetime(2026, 10, 31, tzinfo=UTC),
        text="short description",
        format="video",
        source_name="yt",
        minutes=42,
    )
    feeds = FakeFeeds()
    _run(sqlite_session_factory, [_cfg("yt")], {"yt": [video]}, feeds=feeds)

    assert feeds.calls == []
    with sqlite_session_factory() as session:
        stored = session.scalars(select(ContentItem)).one()
        assert (stored.format, stored.minutes) == ("video", 42)


class UsageCollector(FakeCollector):
    def __init__(self, source: SourceConfig, items: list[Item]) -> None:
        super().__init__(source, items)
        self.usage = StageUsage(
            stage="linkedin_search",
            model="claude-sonnet-5-5",
            input_tokens=1200,
            output_tokens=300,
            cost_usd=0.0081,
        )


def test_claude_usage_of_a_source_is_recorded_in_agent_runs(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    item = _item("https://www.linkedin.com/pulse/a", "Pulse A")
    asyncio.run(
        collect(
            sqlite_session_factory,
            {FEEDS: FakeFeeds()},
            [_cfg("linkedin-pulse")],
            SINCE,
            collector_factory=lambda cfg, _clients: UsageCollector(cfg, [item]),
        )
    )
    with sqlite_session_factory() as session:
        runs = {r.stage: r for r in session.scalars(select(AgentRun))}
    assert runs["linkedin_search"].model == "claude-sonnet-5-5"
    assert (runs["linkedin_search"].input_tokens, runs["linkedin_search"].output_tokens) == (
        1200,
        300,
    )
    assert runs["collect"].status == "success"


def test_excerpt_keeps_best_text_truncated(sqlite_session_factory: Callable[[], Session]) -> None:
    page = "palavra " * 1000  # 8000 chars, downloaded page
    feeds = FakeFeeds({"https://blog.example.com/short": page})
    plan: dict[str, list[Item] | Exception] = {
        "blog": [
            _item("https://blog.example.com/short", "Short", text="teaser only"),
            _item("https://blog.example.com/full", "Full", text=LONG_TEXT),
        ]
    }
    _run(sqlite_session_factory, [_cfg("blog")], plan, feeds=feeds)
    with sqlite_session_factory() as session:
        excerpts = {i.title: i.excerpt for i in session.scalars(select(ContentItem))}
    assert excerpts["Short"] is not None and excerpts["Short"].startswith("palavra")
    assert len(excerpts["Short"]) == 4000
    assert excerpts["Full"] == LONG_TEXT.strip()


def test_unusable_urls_are_skipped_not_fatal(sqlite_session_factory: Callable[[], Session]) -> None:
    plan: dict[str, list[Item] | Exception] = {
        "blog": [
            _item("https://blog.example.com:99999/bad-port", "Bad port"),
            _item("javascript:alert(1)", "Script"),
            _item("ftp://blog.example.com/file", "FTP"),
            _item("https://blog.example.com/" + "a" * 1200, "Too long"),
            _item("https://blog.example.com/ok", "Fine"),
        ]
    }
    report = _run(sqlite_session_factory, [_cfg("blog")], plan)
    (source,) = report.sources
    assert (source.stored, source.invalid, source.error) == (1, 4, None)


def test_storage_failure_rolls_back_only_that_source(
    sqlite_session_factory: Callable[[], Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    from agents.orchestrator import collect as collect_module

    original = collect_module._estimate

    async def flaky(item: Item, *args: Any) -> Any:
        if item.source_name == "broken":
            raise RuntimeError("db constraint")
        return await original(item, *args)

    monkeypatch.setattr(collect_module, "_estimate", flaky)
    plan: dict[str, list[Item] | Exception] = {
        "broken": [_item("https://broken.example.com/a", "Broken A", source="broken")],
        "blog": [_item("https://blog.example.com/b", "Blog B")],
    }
    report = _run(sqlite_session_factory, [_cfg("broken"), _cfg("blog")], plan)

    assert report.failed == ["broken"]
    with sqlite_session_factory() as session:
        titles = [i.title for i in session.scalars(select(ContentItem))]
    assert titles == ["Blog B"]


def test_unexpected_error_marks_the_run_as_failed(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    def factory(cfg: SourceConfig, clients: Clients) -> Collector:
        raise KeyError("no client for this source type")

    with pytest.raises(KeyError):
        asyncio.run(
            collect(
                sqlite_session_factory,
                {FEEDS: FakeFeeds()},
                [_cfg("blog")],
                SINCE,
                collector_factory=factory,
            )
        )
    with sqlite_session_factory() as session:
        run = session.scalars(select(AgentRun)).one()
    assert (run.status, run.error) == ("error", "aborted:KeyError")
    assert run.finished_at is not None
