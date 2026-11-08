"""Curation candidates: the best summarized items never used in a pill for this user."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import ContentItem, Digest, DigestItem

WINDOW_DAYS = 3
HISTORY_DAYS = 7


@dataclass(frozen=True)
class Candidate:
    id: int
    title: str
    url: str
    source: str
    format: str
    minutes: int
    topic: str
    level: str | None
    language: str
    score: float
    summary: str

    def as_prompt(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "source": self.source,
            "format": self.format,
            "minutes": self.minutes,
            "topic": self.topic,
            "level": self.level,
            "language": self.language,
            "score": self.score,
            "summary_pt": self.summary,
        }


def load_candidates(session: Session, user_id: int, now: datetime, limit: int) -> list[Candidate]:
    used = select(DigestItem.item_id).join(Digest).where(Digest.user_id == user_id)
    query = (
        select(ContentItem)
        .where(
            ContentItem.relevant.is_(True),
            ContentItem.summary_pt.is_not(None),
            ContentItem.minutes.is_not(None),
            ContentItem.topic.is_not(None),
            ContentItem.collected_at >= now - timedelta(days=WINDOW_DAYS),
            ContentItem.id.not_in(used),  # nothing repeated from previous pills
        )
        .order_by(ContentItem.score.desc().nulls_last(), ContentItem.id)
        .limit(limit)
    )
    return [
        Candidate(
            id=item.id,
            title=item.title,
            url=item.canonical_url,
            source=item.source.name,
            format=item.format,
            minutes=int(item.minutes or 0),
            topic=str(item.topic),
            level=item.level,
            language=item.language,
            score=float(item.score or 0.0),
            summary=str(item.summary_pt),
        )
        for item in session.scalars(query)
    ]


def recent_history(session: Session, user_id: int, day: date) -> dict[str, Any]:
    """Topics and sources of the user's recent pills, so the curator can vary."""
    query = (
        select(ContentItem)
        .join(DigestItem, DigestItem.item_id == ContentItem.id)
        .join(Digest, Digest.id == DigestItem.digest_id)
        .where(
            Digest.user_id == user_id,
            Digest.status == "ready",
            Digest.date >= day - timedelta(days=HISTORY_DAYS),
            Digest.date < day,
        )
    )
    items: Sequence[ContentItem] = session.scalars(query).all()
    return {
        "days": HISTORY_DAYS,
        "topics": dict(Counter(str(i.topic) for i in items)),
        "sources": dict(Counter(i.source.name for i in items)),
    }
