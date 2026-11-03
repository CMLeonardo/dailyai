from agents.collectors.base import items_from_raw
from agents.common.sources import SourceConfig

SOURCE = SourceConfig(type="rss", name="blog", url="https://blog.example.com/feed")


def test_malformed_raw_items_are_skipped() -> None:
    raws = [
        {
            "url": "https://blog.example.com/a",
            "title": "A",
            "published_at": "2026-11-01T10:00:00+00:00",
        },
        {"title": "no url"},
        {"url": "https://blog.example.com/b", "title": "B", "published_at": "not a date"},
        "not a dict",
        {"url": "https://blog.example.com/c", "title": "C", "format": "podcast-xxl"},
    ]
    items = items_from_raw(raws, SOURCE)
    assert [i.title for i in items] == ["A", "C"]
    assert items[1].format == "text"  # unknown format falls back to the source's


def test_non_list_payload_gives_no_items() -> None:
    assert items_from_raw(None, SOURCE) == []
    assert items_from_raw({"oops": 1}, SOURCE) == []
