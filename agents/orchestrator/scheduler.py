"""Daily pipeline in the worker (APScheduler): collect -> triage/summaries -> pill.

Runs every day at `schedule.pipeline_hour` (config/agents.yaml) in the owner's timezone.
If the computer was off at that time, the pipeline runs as soon as the worker starts
(tecnico.md: "Se o computador estava desligado às 5h, o worker gera a pílula assim que
voltar"). A failing step is logged and never stops the next ones.
"""

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from agents.collectors.mcp_client import connect_all
from agents.common.config import load_agents_config, load_schedule_config
from agents.common.secrets import read_oauth_token
from agents.common.sources import load_sources
from agents.orchestrator.collect import DEFAULT_SINCE_HOURS, collect
from agents.orchestrator.curate import run as run_curate
from agents.summarizer.summarizer import run_summarizer
from agents.triage.triage import run_triage
from api.db import get_engine
from api.models import User
from api.models.user import DEFAULT_TIMEZONE
from api.services.digests import find_digest, local_today, owner
from api.services.study import close_days

logger = logging.getLogger("dailyai.scheduler")

JOB_ID = "daily-pipeline"
CLOSE_JOB_ID = "close-study-days"
CLOSE_HOUR, CLOSE_MINUTE = 0, 5  # tecnico.md: closes the previous day at 00:05 local
MISFIRE_GRACE = timedelta(hours=12)  # laptop asleep at 5h: still run when it wakes up

Step = Callable[[], Awaitable[object]]
SessionFactory = Callable[[], Session]


@dataclass
class Pipeline:
    steps: Sequence[tuple[str, Step]]
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def run(self) -> dict[str, str]:
        """Runs every step in order; one run at a time. Returns step -> ok | ErrorType."""
        results: dict[str, str] = {}
        async with self._lock:
            logger.info("daily pipeline started")
            for name, step in self.steps:
                try:
                    await step()
                    results[name] = "ok"
                except Exception as exc:  # the next steps still run
                    results[name] = type(exc).__name__
                    logger.warning("pipeline step %s failed: %s", name, type(exc).__name__)
            logger.info("daily pipeline finished: %s", results)
        return results


def default_pipeline(session_factory: SessionFactory) -> Pipeline:
    async def _collect() -> None:
        since = datetime.now(UTC) - timedelta(hours=DEFAULT_SINCE_HOURS)
        async with connect_all() as clients:
            await collect(session_factory, clients, load_sources(), since)

    async def _enrich() -> None:
        stages, token = load_agents_config(), read_oauth_token()
        await run_triage(session_factory, stage=stages["triage"], oauth_token=token)
        await run_summarizer(session_factory, stage=stages["summarizer"], oauth_token=token)

    async def _curate() -> None:
        await run_curate(
            session_factory, stages=load_agents_config(), oauth_token=read_oauth_token()
        )

    return Pipeline(steps=[("collect", _collect), ("enrich", _enrich), ("curate", _curate)])


def close_study_days(session_factory: SessionFactory, now: datetime | None = None) -> None:
    """Auto-closes forgotten sessions and recomputes every user's streak (idempotent)."""
    with session_factory() as session:
        users = list(session.scalars(select(User).order_by(User.id)))
        close_days(session, users, now or datetime.now(UTC))
    logger.info("study days closed for %s user(s)", len(users))


def owner_timezone(session_factory: SessionFactory) -> str:
    with session_factory() as session:
        user = owner(session)
        return user.timezone if user is not None else DEFAULT_TIMEZONE


def has_ready_pill_today(session_factory: SessionFactory, now: datetime) -> bool:
    with session_factory() as session:
        user = owner(session)
        if user is None:
            return False
        digest = find_digest(session, user.id, local_today(user.timezone, now))
        return digest is not None and digest.status == "ready"


def should_catch_up(now: datetime, *, timezone: str, hour: int, has_ready: bool) -> bool:
    """True when today's run time has passed in the user's timezone and no pill exists."""
    return now.astimezone(ZoneInfo(timezone)).hour >= hour and not has_ready


def daily_trigger(*, hour: int, timezone: str) -> CronTrigger:
    return CronTrigger(hour=hour, minute=0, timezone=ZoneInfo(timezone))


def build_scheduler(
    pipeline: Pipeline,
    *,
    hour: int,
    timezone: str,
    close_days_job: Callable[[], None] | None = None,
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=ZoneInfo(timezone))
    if close_days_job is not None:
        scheduler.add_job(
            close_days_job,
            CronTrigger(hour=CLOSE_HOUR, minute=CLOSE_MINUTE, timezone=ZoneInfo(timezone)),
            id=CLOSE_JOB_ID,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=int(MISFIRE_GRACE.total_seconds()),
            replace_existing=True,
        )
    scheduler.add_job(
        pipeline.run,
        daily_trigger(hour=hour, timezone=timezone),
        id=JOB_ID,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=int(MISFIRE_GRACE.total_seconds()),
        replace_existing=True,
    )
    return scheduler


async def serve(
    stop_event: threading.Event,
    *,
    session_factory: SessionFactory | None = None,
    pipeline: Pipeline | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> None:
    """Schedules the daily pipeline, catches up a missed day, and waits for shutdown."""
    factory = session_factory or sessionmaker(get_engine(), expire_on_commit=False)
    daily = pipeline or default_pipeline(factory)
    hour = load_schedule_config().pipeline_hour
    timezone = owner_timezone(factory)

    def close_job() -> None:
        try:
            close_study_days(factory)
        except Exception as exc:  # never takes the worker down
            logger.warning("closing study days failed: %s", type(exc).__name__)

    scheduler = build_scheduler(daily, hour=hour, timezone=timezone, close_days_job=close_job)
    scheduler.start()
    close_job()  # idempotent: covers a computer that was off at 00:05
    job = scheduler.get_job(JOB_ID)
    logger.info("next daily pipeline at %s (%s)", job.next_run_time if job else "?", timezone)

    catch_up: asyncio.Task[dict[str, str]] | None = None
    now = clock()
    if should_catch_up(
        now, timezone=timezone, hour=hour, has_ready=has_ready_pill_today(factory, now)
    ):
        logger.info("no pill yet today and it is past %02d:00: running the pipeline now", hour)
        catch_up = asyncio.create_task(daily.run())

    try:
        await asyncio.to_thread(stop_event.wait)
    finally:
        scheduler.shutdown(wait=False)
        if catch_up is not None and not catch_up.done():
            catch_up.cancel()
