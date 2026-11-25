import asyncio
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from agents.common.config import AgentsConfigError, load_schedule_config
from agents.orchestrator.scheduler import (
    CLOSE_HOUR,
    CLOSE_MINUTE,
    Pipeline,
    close_study_days,
    daily_trigger,
    has_ready_pill_today,
    owner_timezone,
    serve,
    should_catch_up,
)
from api.models import Digest, User

SP = "America/Sao_Paulo"


def test_daily_run_is_at_5h_in_sao_paulo_not_utc() -> None:
    trigger = daily_trigger(hour=5, timezone=SP)
    now = datetime(2026, 11, 8, 1, 0, tzinfo=UTC)  # 22:00 on Nov 7 in São Paulo
    next_run = trigger.get_next_fire_time(None, now)
    assert next_run is not None
    assert next_run.astimezone(UTC) == datetime(2026, 11, 8, 8, 0, tzinfo=UTC)  # 05:00 -03


@pytest.mark.parametrize(
    ("utc_hour", "has_ready", "expected"),
    [
        (10, False, True),  # 07:00 in SP, no pill yet: catch up
        (10, True, False),  # pill already there
        (7, False, False),  # 04:00 in SP: the 5h run will happen
        (8, False, True),  # exactly 05:00 in SP
    ],
)
def test_should_catch_up(utc_hour: int, has_ready: bool, expected: bool) -> None:
    now = datetime(2026, 11, 8, utc_hour, 0, tzinfo=UTC)
    assert should_catch_up(now, timezone=SP, hour=5, has_ready=has_ready) is expected


def test_failing_step_does_not_stop_the_next_ones() -> None:
    ran: list[str] = []

    async def ok(name: str) -> None:
        ran.append(name)

    async def boom() -> None:
        ran.append("enrich")
        raise RuntimeError("quota")

    pipeline = Pipeline(
        steps=[
            ("collect", lambda: ok("collect")),
            ("enrich", boom),
            ("curate", lambda: ok("curate")),
        ]
    )
    results = asyncio.run(pipeline.run())
    assert ran == ["collect", "enrich", "curate"]
    assert results == {"collect": "ok", "enrich": "RuntimeError", "curate": "ok"}


def test_runs_never_overlap() -> None:
    events: list[str] = []

    async def slow() -> None:
        events.append("start")
        await asyncio.sleep(0.01)
        events.append("end")

    async def both() -> None:
        pipeline = Pipeline(steps=[("collect", slow)])
        await asyncio.gather(pipeline.run(), pipeline.run())

    asyncio.run(both())
    assert events == ["start", "end", "start", "end"]


def _owner(factory: Callable[[], Session], *, pill_on: date | None = None) -> None:
    now = datetime(2026, 11, 8, 12, tzinfo=UTC)
    with factory() as session:
        user = User(name="Dono", timezone=SP, push_hour=9, created_at=now)
        session.add(user)
        session.flush()
        if pill_on is not None:
            session.add(Digest(user_id=user.id, date=pill_on, status="ready", generated_at=now))
        session.commit()


def test_ready_pill_detection_uses_the_local_day(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    _owner(sqlite_session_factory, pill_on=date(2026, 11, 8))
    assert owner_timezone(sqlite_session_factory) == SP
    assert has_ready_pill_today(sqlite_session_factory, datetime(2026, 11, 8, 12, tzinfo=UTC))
    # 01:00 UTC on Nov 9 is still Nov 8 in São Paulo
    assert has_ready_pill_today(sqlite_session_factory, datetime(2026, 11, 9, 1, tzinfo=UTC))
    assert not has_ready_pill_today(sqlite_session_factory, datetime(2026, 11, 9, 12, tzinfo=UTC))


def test_serve_catches_up_a_missed_day_then_stops(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    _owner(sqlite_session_factory)  # no pill today
    stop = threading.Event()
    ran: list[str] = []

    async def step() -> None:
        ran.append("pipeline")
        stop.set()

    asyncio.run(
        serve(
            stop,
            session_factory=sqlite_session_factory,
            pipeline=Pipeline(steps=[("curate", step)]),
            clock=lambda: datetime(2026, 11, 8, 12, tzinfo=UTC),  # 09:00 in SP
        )
    )
    assert ran == ["pipeline"]


def test_serve_does_not_rerun_when_the_pill_exists(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    _owner(sqlite_session_factory, pill_on=date(2026, 11, 8))
    stop = threading.Event()
    ran: list[str] = []

    async def step() -> None:
        ran.append("pipeline")

    async def main() -> None:
        task = asyncio.create_task(
            serve(
                stop,
                session_factory=sqlite_session_factory,
                pipeline=Pipeline(steps=[("curate", step)]),
                clock=lambda: datetime(2026, 11, 8, 12, tzinfo=UTC),
            )
        )
        await asyncio.sleep(0.05)
        stop.set()
        await task

    asyncio.run(main())
    assert ran == []


def test_schedule_config(tmp_path: Path) -> None:
    assert load_schedule_config().pipeline_hour == 5
    bad = tmp_path / "agents.yaml"
    bad.write_text("schedule:\n  pipeline_hour: 25\nstages: {}\n", encoding="utf-8")
    with pytest.raises(AgentsConfigError, match="pipeline_hour"):
        load_schedule_config(bad)


def test_days_close_at_0005_in_sao_paulo() -> None:
    from zoneinfo import ZoneInfo

    from apscheduler.triggers.cron import CronTrigger

    trigger = CronTrigger(hour=CLOSE_HOUR, minute=CLOSE_MINUTE, timezone=ZoneInfo(SP))
    now = datetime(2026, 11, 25, 12, tzinfo=UTC)
    next_run = trigger.get_next_fire_time(None, now)
    assert next_run is not None
    assert next_run.astimezone(UTC) == datetime(2026, 11, 26, 3, 5, tzinfo=UTC)  # 00:05 -03


def test_close_study_days_auto_closes_forgotten_sessions(
    sqlite_session_factory: Callable[[], Session],
) -> None:
    from sqlalchemy import select

    from api.models import Streak
    from api.services import study

    _owner(sqlite_session_factory)
    with sqlite_session_factory() as session:
        user = session.scalars(select(User)).one()
        study.start_session(session, user, datetime(2026, 11, 8, 12, tzinfo=UTC))
        session.commit()
    close_study_days(sqlite_session_factory, now=datetime(2026, 11, 9, 3, 5, tzinfo=UTC))
    with sqlite_session_factory() as session:
        user = session.scalars(select(User)).one()
        assert study.open_session(session, user) is None
        streak = session.scalars(select(Streak)).one()
        assert (streak.current, streak.closed_through) == (1, date(2026, 11, 8))
