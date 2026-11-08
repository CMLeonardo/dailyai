"""Read side of the daily pill, shared by the API and the show_digest command."""

from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.labels import format_label, level_label, topic_label
from api.models import Digest, User


def local_today(timezone: str, now: datetime | None = None) -> date:
    """The user's calendar day (never UTC), per CLAUDE.md."""
    return (now or datetime.now(UTC)).astimezone(ZoneInfo(timezone)).date()


def owner(session: Session) -> User | None:
    """Personal phase: the single user (the first one)."""
    return session.scalars(select(User).order_by(User.id).limit(1)).first()


def find_digest(session: Session, user_id: int, day: date) -> Digest | None:
    return session.scalars(
        select(Digest).where(Digest.user_id == user_id, Digest.date == day)
    ).first()


def digest_view(digest: Digest) -> dict[str, Any]:
    return {
        "date": digest.date.isoformat(),
        "status": digest.status,
        "total_minutes": digest.total_minutes,
        "opening": digest.opening,
        "generated_at": digest.generated_at.isoformat(),
        "items": [
            {
                "position": di.position,
                "title": di.item.title,
                "url": di.item.canonical_url,
                "source": di.item.source.name,
                "format": di.item.format,
                "format_label": format_label(di.item.format),
                "minutes": di.item.minutes,
                "topic": di.item.topic,
                "topic_label": topic_label(di.item.topic),
                "level": di.item.level,
                "level_label": level_label(di.item.level),
                "language": di.item.language,
                "summary": di.item.summary_pt,
                "reason": di.reason,
                "consumed_at": di.consumed_at.isoformat() if di.consumed_at else None,
            }
            for di in digest.items
        ],
    }


def today_view(session: Session, now: datetime | None = None) -> dict[str, Any] | None:
    user = owner(session)
    if user is None:
        return None
    digest = find_digest(session, user.id, local_today(user.timezone, now))
    return digest_view(digest) if digest is not None and digest.status == "ready" else None
