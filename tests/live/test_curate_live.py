"""Real curation (Opus) + opening (Sonnet) over fictional candidates. Spends Pro quota: -m live."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.common.config import load_agents_config
from agents.common.secrets import MissingSecretError, read_oauth_token
from agents.curator.candidates import load_candidates
from agents.orchestrator.curate import run
from agents.validator.rules import hard_violations
from api.models import ContentItem, Digest, Source, User

SPEC = [
    ("Running LLM agents in production", "infoq", "text", 10, "ai_agents", 9.0),
    ("New open model with long context", "openai-news", "text", 8, "ai_evolution", 8.5),
    ("Sociotechnical architecture talk", "yt-goto", "video", 14, "software_engineering", 8.0),
    ("Spec-driven development in practice", "linkedin-pulse", "text", 7, "emerging_methods", 7.5),
    ("Editor tooling with AI assistants", "devto", "text", 6, "software_development", 7.0),
    ("Scaling laws revisited", "arxiv-cs-ai", "paper", 30, "ai_evolution", 6.5),
]


@pytest.mark.live
def test_live_curation_builds_a_valid_pill(sqlite_session_factory: Callable[[], Session]) -> None:
    try:
        token = read_oauth_token()
    except MissingSecretError:
        pytest.skip("claude_code_oauth_token secret not available")
    now = datetime.now(UTC)
    with sqlite_session_factory() as session:
        session.add(User(name="Dono", timezone="America/Sao_Paulo", push_hour=9, created_at=now))
        for n, (title, src, fmt, minutes, topic, score) in enumerate(SPEC):
            source = Source(
                type="rss",
                name=src,
                url=f"https://{src}.example.com",
                language="en",
                active=True,
                weight=1.0,
                max_items=20,
            )
            session.add(source)
            session.flush()
            session.add(
                ContentItem(
                    source_id=source.id,
                    canonical_url=f"https://example.com/{n}",
                    title_hash=f"h{n}",
                    title=title,
                    format=fmt,
                    language="en",
                    minutes=minutes,
                    collected_at=now,
                    relevant=True,
                    topic=topic,
                    level="intermediate",
                    score=score,
                    triaged_at=now,
                    summary_pt=f"Resumo sobre {title.lower()}.",
                    summarized_at=now,
                )
            )
        session.commit()
        everything = {c.id: c for c in load_candidates(session, 999, now, 30)}

    (result,) = asyncio.run(
        run(sqlite_session_factory, stages=load_agents_config(), oauth_token=token)
    )

    assert result.status == "ready", result.error
    with sqlite_session_factory() as session:
        digest = session.scalars(select(Digest)).one()
        ids = [di.item_id for di in digest.items]
        assert hard_violations(ids, everything) == []
        assert all(di.reason for di in digest.items)
        assert digest.opening
