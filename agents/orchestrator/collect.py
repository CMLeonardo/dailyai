"""Daily collection: sources -> normalize -> dedupe -> estimate time -> content_items.

No AI except the LinkedIn search source, whose Claude usage is recorded in agent_runs.

Run inside the worker container:
    python -m agents.orchestrator.collect [--since-hours 36] [--page-limit 60]
"""

import argparse
import asyncio
import logging
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from agents.collectors.base import FEEDS, Clients, Collector, Item, StageUsage
from agents.collectors.estimate import is_short, reading_minutes, word_count
from agents.collectors.mcp_client import connect_all
from agents.collectors.normalize import safe_canonical_url, title_hash
from agents.collectors.sources import build_collector
from agents.common.auth import ensure_no_api_billing
from agents.common.sources import SourceConfig, load_sources
from agents.common.usage import record_run
from api.db import get_engine
from api.log_masking import configure_logging
from api.models import AgentRun, ContentItem, Source

logger = logging.getLogger("dailyai.collect")

STAGE = "collect"
DEFAULT_SINCE_HOURS = 36  # covers a missed day when the computer was off
DEFAULT_PAGE_LIMIT = 60  # article pages downloaded per run
TITLE_DEDUP_DAYS = 30  # same title from another URL within this window = duplicate
EXCERPT_CHARS = 4000  # text kept for triage and summaries

CollectorFactory = Callable[[SourceConfig, Clients], Collector]


@dataclass
class SourceReport:
    name: str
    fetched: int = 0
    stored: int = 0
    duplicates: int = 0
    invalid: int = 0  # items dropped for an unusable URL
    error: str | None = None


@dataclass
class CollectReport:
    run_id: int
    sources: list[SourceReport] = field(default_factory=list)
    pages_fetched: int = 0

    @property
    def stored(self) -> int:
        return sum(s.stored for s in self.sources)

    @property
    def failed(self) -> list[str]:
        return [s.name for s in self.sources if s.error]


@dataclass
class _PageBudget:
    remaining: int
    used: int = 0


def sync_sources(session: Session, configs: Sequence[SourceConfig]) -> dict[str, Source]:
    """Upsert configured sources by name; sources removed from the YAML are deactivated."""
    existing = {s.name: s for s in session.scalars(select(Source))}
    configured = {c.name for c in configs}
    for cfg in configs:
        row = existing.get(cfg.name) or Source(name=cfg.name)
        row.type, row.url, row.language = cfg.type, cfg.url, cfg.language
        row.active, row.weight, row.max_items = cfg.active, cfg.weight, cfg.max_items
        session.add(row)
        existing[cfg.name] = row
    for name, row in existing.items():
        if name not in configured:
            row.active = False
    session.flush()
    return existing


def _is_known(session: Session, url: str, hashed: str, now: datetime) -> bool:
    window = now - timedelta(days=TITLE_DEDUP_DAYS)
    query = select(ContentItem.id).where(
        or_(
            ContentItem.canonical_url == url,
            (ContentItem.title_hash == hashed) & (ContentItem.collected_at >= window),
        )
    )
    return session.scalars(query.limit(1)).first() is not None


def _excerpt(text: str) -> str | None:
    text = text.strip()
    return text[:EXCERPT_CHARS] if text else None


async def _estimate(
    item: Item, cfg: SourceConfig, clients: Clients, budget: _PageBudget
) -> tuple[int | None, str | None]:
    """(minutes, excerpt): the best text seen for the item feeds the AI stages later."""
    if item.minutes is not None:  # real duration (videos)
        return item.minutes, _excerpt(item.text)
    if cfg.default_minutes is not None:
        return cfg.default_minutes, _excerpt(item.text)
    text = item.text
    if cfg.fetch_page and is_short(text):
        if budget.remaining <= 0:
            return None, _excerpt(text)
        budget.remaining -= 1
        budget.used += 1
        try:
            data = await clients[FEEDS].call("fetch_article_text", {"url": item.url})
        except Exception as exc:  # one bad page never stops the run
            logger.info("page text unavailable for %s: %s", cfg.name, type(exc).__name__)
            return None, _excerpt(text)
        page = str(data.get("text") or "")
        if not page:
            return None, _excerpt(text)
        text = page
    return reading_minutes(word_count(text)), _excerpt(text)


async def _store_items(
    session: Session,
    items: Sequence[Item],
    *,
    cfg: SourceConfig,
    source_id: int,
    clients: Clients,
    budget: _PageBudget,
    report: SourceReport,
    seen_urls: set[str],
    seen_hashes: set[str],
) -> tuple[set[str], set[str]]:
    """Adds this source's new items to the session; returns their URLs and title hashes."""
    new_urls: set[str] = set()
    new_hashes: set[str] = set()
    now = datetime.now(UTC)
    for item in items:
        url = safe_canonical_url(item.url)
        if url is None:  # untrusted input that can't be stored: skip, never abort
            report.invalid += 1
            continue
        hashed = title_hash(item.title)
        if (
            url in seen_urls
            or url in new_urls
            or hashed in seen_hashes
            or hashed in new_hashes
            or _is_known(session, url, hashed, now)
        ):
            report.duplicates += 1
            continue
        new_urls.add(url)
        new_hashes.add(hashed)
        minutes, excerpt = await _estimate(item, cfg, clients, budget)
        session.add(
            ContentItem(
                source_id=source_id,
                canonical_url=url,
                title_hash=hashed,
                title=item.title,
                author=item.author,
                published_at=item.published_at,
                format=item.format,
                language=cfg.language,
                minutes=minutes,
                excerpt=excerpt,
                collected_at=now,
            )
        )
        report.stored += 1
    return new_urls, new_hashes


def _abort_run(session: Session, run: AgentRun, exc: BaseException) -> None:
    """Marks the collect run as failed when something unexpected escapes the loop."""
    try:
        session.rollback()
        run.status = "error"
        run.error = f"aborted:{type(exc).__name__}"[:200]
        run.finished_at = datetime.now(UTC)
        session.commit()
    except Exception:  # the database itself may be the problem
        logger.exception("could not mark collect run %s as failed", run.id)


async def collect(
    session_factory: Callable[[], Session],
    clients: Clients,
    configs: Sequence[SourceConfig],
    since: datetime,
    *,
    page_limit: int = DEFAULT_PAGE_LIMIT,
    collector_factory: CollectorFactory = build_collector,
) -> CollectReport:
    budget = _PageBudget(remaining=page_limit)
    with session_factory() as session:
        run = AgentRun(stage=STAGE, model="code", status="running", started_at=datetime.now(UTC))
        session.add(run)
        sources = sync_sources(session, configs)
        session.commit()
        report = CollectReport(run_id=run.id)
        seen_urls: set[str] = set()
        seen_hashes: set[str] = set()

        try:
            for cfg in (c for c in configs if c.active):
                source_report = SourceReport(name=cfg.name)
                report.sources.append(source_report)
                started = datetime.now(UTC)
                collector = collector_factory(cfg, clients)
                try:
                    items = await collector.fetch(since)
                except Exception as exc:  # a failing source never stops the others
                    source_report.error = type(exc).__name__
                    logger.warning("source %s failed: %s: %s", cfg.name, type(exc).__name__, exc)
                    continue
                usage = getattr(collector, "usage", None)
                if isinstance(usage, StageUsage):
                    record_run(
                        session, stage=usage.stage, model=usage.model, started=started, usage=usage
                    )
                    session.commit()
                source_report.fetched = len(items)
                try:
                    new_urls, new_hashes = await _store_items(
                        session,
                        items,
                        cfg=cfg,
                        source_id=sources[cfg.name].id,
                        clients=clients,
                        budget=budget,
                        report=source_report,
                        seen_urls=seen_urls,
                        seen_hashes=seen_hashes,
                    )
                    session.commit()
                except Exception as exc:  # e.g. a DB constraint: drop this source's batch only
                    session.rollback()
                    source_report.error = type(exc).__name__
                    source_report.stored = 0
                    logger.warning("source %s not stored: %s", cfg.name, type(exc).__name__)
                    continue
                seen_urls |= new_urls
                seen_hashes |= new_hashes
        except BaseException as exc:
            _abort_run(session, run, exc)
            raise

        report.pages_fetched = budget.used
        ok = any(s.error is None for s in report.sources)
        run.status = "success" if ok else "error"
        run.error = ("failed:" + ",".join(report.failed))[:200] if report.failed else None
        run.finished_at = datetime.now(UTC)
        session.commit()
        return report


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect content from configured sources.")
    parser.add_argument("--since-hours", type=int, default=DEFAULT_SINCE_HOURS)
    parser.add_argument("--page-limit", type=int, default=DEFAULT_PAGE_LIMIT)
    return parser.parse_args(argv)


async def _run(args: argparse.Namespace) -> CollectReport:
    session_factory = sessionmaker(get_engine(), expire_on_commit=False)
    since = datetime.now(UTC) - timedelta(hours=args.since_hours)
    async with connect_all() as clients:
        return await collect(
            session_factory, clients, load_sources(), since, page_limit=args.page_limit
        )


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging(os.environ.get("LOG_LEVEL") or "INFO")
    ensure_no_api_billing()
    report = asyncio.run(_run(_parse_args(argv)))
    for s in report.sources:
        logger.info(
            "source %-24s fetched=%-3d stored=%-3d duplicates=%-3d invalid=%-2d error=%s",
            s.name,
            s.fetched,
            s.stored,
            s.duplicates,
            s.invalid,
            s.error,
        )
    logger.info(
        "collect done: run_id=%s stored=%s pages_fetched=%s failed=%s",
        report.run_id,
        report.stored,
        report.pages_fetched,
        report.failed,
    )
    return 0 if len(report.failed) < len(report.sources) else 1


if __name__ == "__main__":
    sys.exit(main())
