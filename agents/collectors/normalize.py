"""Canonical URLs and title hashes, used to never store (or suggest) the same item twice."""

import hashlib
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PREFIXES = ("utm_",)
_TRACKING_PARAMS = {"ref", "ref_src", "fbclid", "gclid", "mc_cid", "mc_eid", "source"}


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = f":{parts.port}" if parts.port and parts.port not in (80, 443) else ""
    query = sorted(
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith(_TRACKING_PREFIXES) and k.lower() not in _TRACKING_PARAMS
    )
    path = re.sub(r"/{2,}", "/", parts.path).rstrip("/") or "/"
    return urlunsplit(("https", host + port, path, urlencode(query), ""))


MAX_URL_CHARS = 1000  # content_items.canonical_url column size


def safe_canonical_url(url: object) -> str | None:
    """Canonical URL for untrusted input, or None when it can't be stored safely.

    Feeds and model output are untrusted: a bad URL must never abort the collection.
    """
    if not isinstance(url, str) or len(url) > 4 * MAX_URL_CHARS:
        return None
    try:
        parts = urlsplit(url.strip())
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return None
        _ = parts.port  # raises ValueError on an invalid port
        canonical = canonical_url(url)
    except ValueError:
        return None
    return canonical if len(canonical) <= MAX_URL_CHARS else None


def title_hash(title: str) -> str:
    folded = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    words = re.findall(r"[a-z0-9]+", folded)
    return hashlib.sha256(" ".join(words).encode()).hexdigest()
