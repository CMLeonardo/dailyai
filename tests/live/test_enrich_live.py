"""Real triage + summary of 2 fictional items with Haiku. Spends a little Pro quota: -m live."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.common.config import load_agents_config
from agents.common.secrets import MissingSecretError, read_oauth_token
from agents.summarizer.summarizer import run_summarizer
from agents.triage.triage import TOPICS, run_triage
from api.models import ContentItem, Source


@pytest.mark.live
def test_live_triage_and_summary(sqlite_session_factory: Callable[[], Session]) -> None:
    try:
        token = read_oauth_token()
    except MissingSecretError:
        pytest.skip("claude_code_oauth_token secret not available")
    now = datetime.now(UTC)
    with sqlite_session_factory() as session:
        source = Source(
            type="rss",
            name="blog",
            url="https://blog.example.com/feed",
            language="en",
            active=True,
            weight=1.0,
            max_items=20,
        )
        session.add(source)
        session.flush()
        for i, (title, text) in enumerate(
            [
                (
                    "Lessons from running LLM agents in production",
                    "We describe tool contracts, timeouts, evals and tracing for agents.",
                ),
                (
                    "Best chocolate cake recipe",
                    "Mix flour, sugar and cocoa, then bake for 35 minutes.",
                ),
            ]
        ):
            session.add(
                ContentItem(
                    source_id=source.id,
                    canonical_url=f"https://blog.example.com/{i}",
                    title_hash=f"h{i}",
                    title=title,
                    format="text",
                    language="en",
                    minutes=6,
                    excerpt=text,
                    collected_at=now,
                )
            )
        session.commit()
    config = load_agents_config()

    asyncio.run(run_triage(sqlite_session_factory, stage=config["triage"], oauth_token=token))
    asyncio.run(
        run_summarizer(sqlite_session_factory, stage=config["summarizer"], oauth_token=token)
    )

    with sqlite_session_factory() as session:
        agents_item, cake = session.scalars(select(ContentItem).order_by(ContentItem.id)).all()
    assert agents_item.relevant is True and agents_item.topic in TOPICS
    assert cake.relevant is False
    assert agents_item.summary_pt and len(agents_item.summary_pt) <= 400
