"""Builds today's pill for each user: candidates -> curator -> validation -> opening.

Run inside the worker container:
    python -m agents.orchestrator.curate [--date YYYY-MM-DD] [--force]
"""

import argparse
import asyncio
import logging
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from agents.common.auth import ForbiddenApiKeyError, ensure_no_api_billing
from agents.common.claude import QueryFn
from agents.common.config import StageConfig, load_agents_config
from agents.common.secrets import MissingSecretError, read_oauth_token
from agents.curator.candidates import load_candidates, recent_history
from agents.curator.curator import STAGE as CURATOR
from agents.curator.curator import curate
from agents.curator.opening import STAGE as OPENING
from agents.curator.opening import write_opening
from api.db import get_engine
from api.log_masking import configure_logging
from api.models import Digest, DigestItem, User
from api.services.digests import find_digest, local_today

logger = logging.getLogger("dailyai.curate")
DEFAULT_CANDIDATES = 30


@dataclass
class DigestResult:
    user_id: int
    date: date
    status: str  # ready | failed | skipped
    items: int = 0
    total_minutes: int = 0
    method: str | None = None
    error: str | None = None


async def build_digest(
    session: Session,
    user: User,
    *,
    day: date,
    stages: dict[str, StageConfig],
    oauth_token: str,
    force: bool = False,
    query_fn: QueryFn | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> DigestResult:
    existing = find_digest(session, user.id, day)
    if existing is not None and existing.status == "ready" and not force:
        return DigestResult(user.id, day, "skipped", len(existing.items), existing.total_minutes)
    if existing is not None:  # regenerate: its items become candidates again
        session.delete(existing)
        session.commit()

    curator_stage = stages[CURATOR]
    candidates = load_candidates(
        session, user.id, clock(), curator_stage.max_items or DEFAULT_CANDIDATES
    )
    selection = None
    if candidates:
        selection = await curate(
            session,
            candidates,
            history=recent_history(session, user.id, day),
            stage=curator_stage,
            oauth_token=oauth_token,
            query_fn=query_fn,
            clock=clock,
        )
    if selection is None:
        error = "not enough material for a valid pill"
        session.add(
            Digest(user_id=user.id, date=day, status="failed", error=error, generated_at=clock())
        )
        session.commit()
        return DigestResult(user.id, day, "failed", error=error)

    by_id = {c.id: c for c in candidates}
    chosen = [by_id[i] for i, _ in selection.items]
    opening = await write_opening(
        session,
        chosen,
        stage=stages[OPENING],
        oauth_token=oauth_token,
        query_fn=query_fn,
        clock=clock,
    )
    digest = Digest(
        user_id=user.id,
        date=day,
        status="ready",
        total_minutes=sum(c.minutes for c in chosen),
        opening=opening,
        generated_at=clock(),
        items=[
            DigestItem(item_id=item_id, position=position, reason=reason)
            for position, (item_id, reason) in enumerate(selection.items, start=1)
        ],
    )
    session.add(digest)
    session.commit()
    return DigestResult(
        user.id, day, "ready", len(chosen), digest.total_minutes, method=selection.method
    )


async def run(
    session_factory: Callable[[], Session],
    *,
    stages: dict[str, StageConfig],
    oauth_token: str,
    day: date | None = None,
    force: bool = False,
    query_fn: QueryFn | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> list[DigestResult]:
    results: list[DigestResult] = []
    with session_factory() as session:
        users = session.scalars(select(User).order_by(User.id)).all()
        for user in users:
            user_day = day or local_today(user.timezone, clock())
            results.append(
                await build_digest(
                    session,
                    user,
                    day=user_day,
                    stages=stages,
                    oauth_token=oauth_token,
                    force=force,
                    query_fn=query_fn,
                    clock=clock,
                )
            )
    return results


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build today's pill for each user.")
    parser.add_argument("--date", type=date.fromisoformat, help="local day (YYYY-MM-DD)")
    parser.add_argument("--force", action="store_true", help="rebuild a ready pill")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging(os.environ.get("LOG_LEVEL") or "INFO")
    args = _parse_args(argv)
    try:
        ensure_no_api_billing()
        token = read_oauth_token()
    except (ForbiddenApiKeyError, MissingSecretError) as exc:
        logger.error("%s", exc)
        return 1
    session_factory = sessionmaker(get_engine(), expire_on_commit=False)
    results = asyncio.run(
        run(
            session_factory,
            stages=load_agents_config(),
            oauth_token=token,
            day=args.date,
            force=args.force,
        )
    )
    if not results:
        logger.error("no users: run python -m agents.orchestrator.users add --name ...")
        return 1
    for r in results:
        logger.info(
            "user %s %s: %s items=%s minutes=%s method=%s error=%s",
            r.user_id,
            r.date,
            r.status,
            r.items,
            r.total_minutes,
            r.method,
            r.error,
        )
    return 1 if any(r.status == "failed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
