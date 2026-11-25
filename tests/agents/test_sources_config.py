from pathlib import Path

import pytest

from agents.common.sources import SourcesConfigError, load_sources


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_repo_sources_load_with_defaults() -> None:
    sources = {s.name: s for s in load_sources()}
    assert {"hackernews", "devto", "martin-fowler", "r-localllama", "arxiv-cs-ai"} <= sources.keys()
    assert sources["martin-fowler"].language == "en"
    assert sources["arxiv-cs-ai"].format == "paper"
    assert sources["arxiv-cs-ai"].default_minutes == 30
    assert sources["r-localllama"].fetch_page is False
    assert "llm" in sources["hackernews"].params["keywords"]
    youtube = [s for s in sources.values() if s.type == "youtube"]
    assert len(youtube) == 8
    assert all(str(s.params["channel_id"]).startswith("UC") for s in youtube)
    assert all(s.format == "video" for s in youtube)
    assert sources["linkedin-pulse"].type == "linkedin"


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ("{type: rss, name: a, url: 'http://insecure.example.com'}", "https"),
        ("{type: twitter, name: a, url: 'https://x.com'}", "type must be"),
        ("{type: rss, name: a, url: 'https://a.example.com', max_items: 0}", "max_items"),
        ("{type: hackernews, name: a, url: 'https://hn.example.com'}", "params missing"),
        ("{type: rss, name: a, url: 'https://a.example.com', colour: red}", "unknown keys"),
        ("{type: rss, name: a, url: 'https://a.example.com', format: podcast}", "format"),
    ],
)
def test_invalid_source_is_rejected(tmp_path: Path, entry: str, message: str) -> None:
    with pytest.raises(SourcesConfigError, match=message):
        load_sources(_write(tmp_path, f"sources:\n  - {entry}\n"))


def test_duplicated_names_are_rejected(tmp_path: Path) -> None:
    body = (
        "sources:\n"
        "  - {type: rss, name: a, url: 'https://a.example.com'}\n"
        "  - {type: rss, name: a, url: 'https://b.example.com'}\n"
    )
    with pytest.raises(SourcesConfigError, match="duplicated"):
        load_sources(_write(tmp_path, body))
