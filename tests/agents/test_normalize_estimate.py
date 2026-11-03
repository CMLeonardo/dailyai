import pytest

from agents.collectors.estimate import is_short, reading_minutes, word_count
from agents.collectors.normalize import canonical_url, safe_canonical_url, title_hash


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "https://Blog.Example.com/post/?utm_source=rss&utm_medium=x",
            "https://blog.example.com/post",
        ),
        ("http://www.example.com/a#comments", "https://example.com/a"),
        ("https://example.com/a?b=2&a=1", "https://example.com/a?a=1&b=2"),
        ("https://example.com//double//slash/", "https://example.com/double/slash"),
        ("https://example.com", "https://example.com/"),
        ("https://example.com/p?ref=hn&id=7", "https://example.com/p?id=7"),
    ],
)
def test_canonical_url(raw: str, expected: str) -> None:
    assert canonical_url(raw) == expected


def test_title_hash_ignores_case_accents_and_punctuation() -> None:
    assert title_hash("Agentes em Produção!") == title_hash("agentes em producao")
    assert title_hash("Agents, in production") != title_hash("Agents in testing")


@pytest.mark.parametrize(("words", "minutes"), [(0, 1), (1, 1), (230, 1), (231, 2), (2300, 10)])
def test_reading_minutes_at_230_wpm(words: int, minutes: int) -> None:
    assert reading_minutes(words) == minutes


def test_word_count_and_short_text() -> None:
    assert word_count("Olá, mundo! 3 palavras") == 4
    assert is_short("just a teaser")
    assert not is_short("word " * 200)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com:99999/x",
        "javascript:alert(1)",
        "ftp://example.com/x",
        "https:///no-host",
        "https://example.com/" + "a" * 1200,
        None,
        42,
    ],
)
def test_safe_canonical_url_rejects_unusable(url: object) -> None:
    assert safe_canonical_url(url) is None


def test_safe_canonical_url_accepts_normal() -> None:
    assert safe_canonical_url("http://www.example.com/a/?utm_x=1") == "https://example.com/a"
