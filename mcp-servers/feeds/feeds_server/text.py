"""HTML to plain text helpers."""

import html
import re
from html.parser import HTMLParser

import trafilatura


class _Stripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def strip_html(fragment: str) -> str:
    """Plain text from a feed snippet (summary/content)."""
    stripper = _Stripper()
    stripper.feed(fragment)
    stripper.close()
    return re.sub(r"\s+", " ", html.unescape(" ".join(stripper.parts))).strip()


def extract_article(document: bytes, url: str) -> str | None:
    """Main text of a full web page, without navigation, comments or boilerplate."""
    text = trafilatura.extract(document, url=url, include_comments=False, include_tables=False)
    return text.strip() if text else None
