"""Study sessions: start, finish, auto-close after 4 h, correction, and streak bookkeeping.

All rules about days use the user's timezone (never UTC): a session counts for the local
day on which it started, even if it crosses midnight.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.labels import TOPIC_LABELS, topic_label
from api.models import DailyStudy, SessionTopic, Streak, StudySession, User
from api.services.streak import StreakState, compute_streak, is_valid

MAX_SESSION = timedelta(hours=4)
MAX_MINUTES = int(MAX_SESSION.total_seconds() // 60)


class StudyError(Exception):
    """Business error with a message in Portuguese for the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code  # not_found | invalid
        self.message = message


@dataclass(frozen=True)
class DayStudy:
    day: date
    minutes: int
    valid: bool
    topics: list[str]


def local_day(timezone: str, moment: datetime) -> date:
    return moment.astimezone(ZoneInfo(timezone)).date()


def _aware(moment: datetime) -> datetime:
    """Postgres returns aware datetimes; SQLite (tests) drops the offset: stored as UTC."""
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _minutes_between(start: datetime, end: datetime) -> int:
    return max(0, min(MAX_MINUTES, int((end - start).total_seconds() // 60)))


def open_session(db: Session, user: User) -> StudySession | None:
    return db.scalars(
        select(StudySession).where(StudySession.user_id == user.id, StudySession.ended_at.is_(None))
    ).first()


def _owned_session(db: Session, user: User, session_id: int) -> StudySession:
    session = db.get(StudySession, session_id)
    if session is None or session.user_id != user.id:
        raise StudyError("not_found", "Sessão de estudo não encontrada.")
    return session


def _validate_topics(topics: Iterable[str]) -> list[str]:
    chosen = list(dict.fromkeys(topics))
    unknown = [t for t in chosen if t not in TOPIC_LABELS]
    if unknown:
        raise StudyError("invalid", f"Tema desconhecido: {', '.join(unknown)}.")
    return chosen


def auto_close_stale(db: Session, user: User, now: datetime) -> list[StudySession]:
    """Closes a session left open for more than 4 h (it counts as 4 h; the user can fix it)."""
    session = open_session(db, user)
    if session is None or now - _aware(session.started_at) < MAX_SESSION:
        return []
    session.ended_at = _aware(session.started_at) + MAX_SESSION
    session.minutes = MAX_MINUTES
    session.auto_closed = True
    _refresh_day(db, user, session.local_day)
    return [session]


def start_session(db: Session, user: User, now: datetime) -> tuple[StudySession, bool]:
    """Opens a session; if one is already open, returns it (idempotent). (session, created)"""
    auto_close_stale(db, user, now)
    existing = open_session(db, user)
    if existing is not None:
        return existing, False
    session = StudySession(user_id=user.id, started_at=now, local_day=local_day(user.timezone, now))
    db.add(session)
    db.flush()
    return session, True


def finish_session(
    db: Session, user: User, session_id: int, topics: Sequence[str], now: datetime
) -> StudySession:
    session = _owned_session(db, user, session_id)
    chosen = _validate_topics(topics)
    if session.ended_at is None:
        started = _aware(session.started_at)
        session.ended_at = min(now, started + MAX_SESSION)
        session.minutes = _minutes_between(started, session.ended_at)
        session.auto_closed = now - started >= MAX_SESSION
    session.topics = [SessionTopic(topic=t) for t in chosen]
    _refresh_day(db, user, session.local_day)
    recompute_streak(db, user, now)
    return session


def correct_session(
    db: Session, user: User, session_id: int, minutes: int, now: datetime
) -> StudySession:
    """Fixes the duration of a finished session (0-240 min), e.g. one closed automatically."""
    session = _owned_session(db, user, session_id)
    if session.ended_at is None:
        raise StudyError("invalid", "Finalize a sessão antes de corrigir a duração.")
    if not 0 <= minutes <= MAX_MINUTES:
        raise StudyError("invalid", f"A duração deve ficar entre 0 e {MAX_MINUTES} minutos.")
    session.minutes = minutes
    session.ended_at = _aware(session.started_at) + timedelta(minutes=minutes)
    session.edited_at = now
    _refresh_day(db, user, session.local_day)
    recompute_streak(db, user, now)
    return session


def _refresh_day(db: Session, user: User, day: date) -> DailyStudy:
    """daily_study for one local day = sum of that day's finished sessions."""
    minutes = sum(
        s.minutes or 0
        for s in db.scalars(
            select(StudySession).where(
                StudySession.user_id == user.id,
                StudySession.local_day == day,
                StudySession.ended_at.is_not(None),
            )
        )
    )
    row = db.scalars(
        select(DailyStudy).where(DailyStudy.user_id == user.id, DailyStudy.local_day == day)
    ).first()
    if row is None:
        row = DailyStudy(user_id=user.id, local_day=day)
        db.add(row)
    row.minutes = minutes
    row.valid = is_valid(minutes)
    db.flush()
    return row


def _streak_row(db: Session, user: User, now: datetime) -> Streak:
    row = db.scalars(select(Streak).where(Streak.user_id == user.id)).first()
    if row is None:
        row = Streak(user_id=user.id, updated_at=now)
        db.add(row)
    return row


def recompute_streak(db: Session, user: User, now: datetime) -> StreakState:
    """Replays the user's days and stores the snapshot; the record never decreases."""
    db.flush()
    today = local_day(user.timezone, now)
    minutes = {
        r.local_day: r.minutes
        for r in db.scalars(select(DailyStudy).where(DailyStudy.user_id == user.id))
    }
    row = _streak_row(db, user, now)
    state = compute_streak(minutes, today, previous_record=row.record or 0)
    row.current = state.current
    row.record = state.record
    row.last_valid_day = state.last_valid_day
    row.days_without_study = state.days_without_study
    row.closed_through = today - timedelta(days=1)
    row.updated_at = now
    db.flush()
    return state


def close_days(db: Session, users: Sequence[User], now: datetime) -> None:
    """Daily job (00:05 local) and worker startup: idempotent for every user."""
    for user in users:
        auto_close_stale(db, user, now)
        recompute_streak(db, user, now)
    db.commit()


def recent_sessions(db: Session, user: User, now: datetime, days: int) -> list[StudySession]:
    """Sessions started in the last `days` local days, newest first (open one included)."""
    since = local_day(user.timezone, now) - timedelta(days=days - 1)
    return list(
        db.scalars(
            select(StudySession)
            .where(StudySession.user_id == user.id, StudySession.local_day >= since)
            .order_by(StudySession.started_at.desc(), StudySession.id.desc())
        )
    )


def session_view(session: StudySession) -> dict[str, Any]:
    return {
        "id": session.id,
        "started_at": _aware(session.started_at).isoformat(),
        "ended_at": _aware(session.ended_at).isoformat() if session.ended_at else None,
        "minutes": session.minutes,
        "local_day": session.local_day.isoformat(),
        "auto_closed": session.auto_closed,
        "edited": session.edited_at is not None,
        "topics": [t.topic for t in session.topics],
    }


def streak_view(state: StreakState) -> dict[str, Any]:
    return {
        "current": state.current,
        "record": state.record,
        "state": state.state,
        "days_without_study": state.days_without_study,
        "days_left_to_lose": state.days_left_to_lose,
        "today_minutes": state.today_minutes,
        "today_valid": state.today_valid,
        "last_valid_day": state.last_valid_day.isoformat() if state.last_valid_day else None,
    }


def history(db: Session, user: User, now: datetime, days: int) -> dict[str, Any]:
    """Per local day (oldest first): minutes, valid, topics; plus totals for the panel."""
    today = local_day(user.timezone, now)
    start = today - timedelta(days=days - 1)
    sessions = db.scalars(
        select(StudySession).where(
            StudySession.user_id == user.id,
            StudySession.ended_at.is_not(None),
        )
    ).all()
    per_day_minutes: Counter[date] = Counter()
    per_day_topics: dict[date, set[str]] = defaultdict(set)
    total_topics: Counter[str] = Counter()
    for s in sessions:
        per_day_minutes[s.local_day] += s.minutes or 0
        for t in s.topics:
            per_day_topics[s.local_day].add(t.topic)
            total_topics[t.topic] += 1
    window = [
        DayStudy(
            day=d,
            minutes=per_day_minutes.get(d, 0),
            valid=is_valid(per_day_minutes.get(d, 0)),
            topics=sorted(per_day_topics.get(d, set())),
        )
        for d in (start + timedelta(days=i) for i in range(days))
    ]
    return {
        "days": [
            {"day": d.day.isoformat(), "minutes": d.minutes, "valid": d.valid, "topics": d.topics}
            for d in window
        ],
        "total_minutes": sum(per_day_minutes.values()),
        "total_hours": round(sum(per_day_minutes.values()) / 60, 1),
        "topics": [
            {"topic": t, "label": topic_label(t), "sessions": n}
            for t, n in total_topics.most_common()
        ],
    }


def utc_now() -> datetime:
    return datetime.now(UTC)
