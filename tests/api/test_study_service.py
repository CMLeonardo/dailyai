from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import DailyStudy, Streak, StudySession, User
from api.services import study

SP = "America/Sao_Paulo"


def _user(db: Session, tz: str = SP) -> User:
    user = User(name="Dono", timezone=tz, push_hour=9, created_at=datetime(2026, 11, 1, tzinfo=UTC))
    db.add(user)
    db.commit()
    return user


def _study(
    db: Session, user: User, start: datetime, minutes: int, topics: list[str] | None = None
) -> StudySession:
    session, _ = study.start_session(db, user, start)
    finished = study.finish_session(
        db, user, session.id, topics or [], start + timedelta(minutes=minutes)
    )
    db.commit()
    return finished


def test_start_is_idempotent_and_one_open_session(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    with sqlite_session_factory() as db:
        user = _user(db)
        now = datetime(2026, 11, 25, 13, tzinfo=UTC)
        first, created = study.start_session(db, user, now)
        again, created_again = study.start_session(db, user, now + timedelta(minutes=5))
        assert created and not created_again
        assert first.id == again.id


def test_two_sessions_of_ten_minutes_make_the_day_valid(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    with sqlite_session_factory() as db:
        user = _user(db)
        _study(db, user, datetime(2026, 11, 25, 12, tzinfo=UTC), 10)
        _study(db, user, datetime(2026, 11, 25, 20, tzinfo=UTC), 10)
        row = db.scalars(select(DailyStudy)).one()
        assert (row.local_day, row.minutes, row.valid) == (date(2026, 11, 25), 20, True)
        state = study.recompute_streak(db, user, datetime(2026, 11, 25, 21, tzinfo=UTC))
        assert (state.current, state.today_valid) == (1, True)


def test_session_crossing_midnight_counts_on_the_start_day(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    with sqlite_session_factory() as db:
        user = _user(db)
        # 23:30 on Nov 25 in São Paulo (02:30 UTC Nov 26), 60 min until 00:30 on Nov 26.
        session = _study(db, user, datetime(2026, 11, 26, 2, 30, tzinfo=UTC), 60)
        assert session.local_day == date(2026, 11, 25)
        assert db.scalars(select(DailyStudy)).one().local_day == date(2026, 11, 25)


def test_daylight_saving_change_uses_the_local_calendar_day(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    # Brazil has no DST since 2019, so a zone that still has it is used.
    with sqlite_session_factory() as db:
        user = _user(db, tz="America/New_York")
        # Nov 1, 2026: clocks go back at 02:00 (EDT -> EST). 23:30 EST on Nov 1 = 04:30 UTC Nov 2.
        late = _study(db, user, datetime(2026, 11, 2, 4, 30, tzinfo=UTC), 20)
        assert late.local_day == date(2026, 11, 1)
        # 23:30 EDT on Oct 31 = 03:30 UTC Nov 1 (before the change).
        before = _study(db, user, datetime(2026, 11, 1, 3, 30, tzinfo=UTC), 20)
        assert before.local_day == date(2026, 10, 31)
        state = study.recompute_streak(db, user, datetime(2026, 11, 2, 15, tzinfo=UTC))
        assert state.current == 2  # Oct 31 and Nov 1, both valid, consecutive


def test_forgotten_session_closes_itself_after_4_hours(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    with sqlite_session_factory() as db:
        user = _user(db)
        start = datetime(2026, 11, 25, 12, tzinfo=UTC)
        study.start_session(db, user, start)
        db.commit()
        closed = study.auto_close_stale(db, user, start + timedelta(hours=9))
        db.commit()
        (session,) = closed
        assert (session.minutes, session.auto_closed) == (240, True)
        assert study.open_session(db, user) is None
        # And the user can correct the duration.
        fixed = study.correct_session(db, user, session.id, 50, start + timedelta(hours=10))
        db.commit()
        assert (fixed.minutes, fixed.edited_at is not None) == (50, True)
        assert db.scalars(select(DailyStudy)).one().minutes == 50


def test_finishing_late_caps_at_4_hours(sqlite_session_factory: Callable[[], Session]) -> None:
    with sqlite_session_factory() as db:
        user = _user(db)
        session = _study(db, user, datetime(2026, 11, 25, 12, tzinfo=UTC), 6 * 60)
        assert (session.minutes, session.auto_closed) == (240, True)


def test_correction_can_revive_a_past_day(sqlite_session_factory: Callable[[], Session]) -> None:
    with sqlite_session_factory() as db:
        user = _user(db)
        s1 = _study(db, user, datetime(2026, 11, 20, 12, tzinfo=UTC), 20)
        s2 = _study(db, user, datetime(2026, 11, 21, 12, tzinfo=UTC), 5)  # too short
        _study(db, user, datetime(2026, 11, 22, 12, tzinfo=UTC), 20)
        now = datetime(2026, 11, 22, 18, tzinfo=UTC)
        assert study.recompute_streak(db, user, now).current == 2  # 20th + 22nd (21st froze)
        study.correct_session(db, user, s2.id, 25, now)
        assert study.recompute_streak(db, user, now).current == 3
        assert s1.local_day == date(2026, 11, 20)


@pytest.mark.parametrize(
    ("action", "message"),
    [
        ("topics", "Tema desconhecido"),
        ("minutes", "entre 0 e 240"),
        ("missing", "não encontrada"),
        ("open", "Finalize a sessão"),
    ],
)
def test_invalid_operations_have_portuguese_messages(
    sqlite_session_factory: Callable[[], Session], action: str, message: str
) -> None:
    with sqlite_session_factory() as db:
        user = _user(db)
        now = datetime(2026, 11, 25, 12, tzinfo=UTC)
        session, _ = study.start_session(db, user, now)
        with pytest.raises(study.StudyError, match=message):
            if action == "topics":
                study.finish_session(db, user, session.id, ["culinaria"], now)
            elif action == "minutes":
                study.finish_session(db, user, session.id, [], now + timedelta(minutes=5))
                study.correct_session(db, user, session.id, 999, now)
            elif action == "missing":
                study.finish_session(db, user, 9999, [], now)
            else:
                study.correct_session(db, user, session.id, 10, now)


def test_history_and_streak_snapshot(sqlite_session_factory: Callable[[], Session]) -> None:
    with sqlite_session_factory() as db:
        user = _user(db)
        _study(db, user, datetime(2026, 11, 24, 12, tzinfo=UTC), 30, ["ai_agents"])
        _study(db, user, datetime(2026, 11, 25, 12, tzinfo=UTC), 45, ["ai_agents", "ai_evolution"])
        now = datetime(2026, 11, 25, 18, tzinfo=UTC)
        data = study.history(db, user, now, days=7)
        assert len(data["days"]) == 7
        assert data["days"][-1] == {
            "day": "2026-11-25",
            "minutes": 45,
            "valid": True,
            "topics": ["ai_agents", "ai_evolution"],
        }
        assert (data["total_minutes"], data["total_hours"]) == (75, 1.2)
        assert data["topics"][0] == {"topic": "ai_agents", "label": "Agentes de IA", "sessions": 2}
        study.close_days(db, [user], now)
        row = db.scalars(select(Streak)).one()
        assert (row.current, row.record, row.closed_through) == (2, 2, date(2026, 11, 24))
