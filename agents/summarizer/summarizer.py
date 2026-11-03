"""Summaries (Haiku): 2-3 sentences in Brazilian Portuguese for the best triaged items."""

import re
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.common.batches import BatchReport, load_prompt, run_item_batches
from agents.common.claude import QueryFn
from agents.common.config import StageConfig
from api.models import ContentItem

STAGE = "summarizer"
PROMPT = "summarizer_v1.md"
WINDOW_DAYS = 3
TEXT_CHARS = 3000
MIN_CHARS, MAX_CHARS = 20, 400

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "summary_pt": {"type": "string"},
                },
                "required": ["id", "summary_pt"],
            },
        }
    },
    "required": ["items"],
}


def select_for_summary(session: Session, now: datetime, limit: int) -> Sequence[ContentItem]:
    """Best relevant items without a summary, highest score first."""
    query = (
        select(ContentItem)
        .where(
            ContentItem.relevant.is_(True),
            ContentItem.triaged_at.is_not(None),
            ContentItem.summary_pt.is_(None),
            ContentItem.collected_at >= now - timedelta(days=WINDOW_DAYS),
        )
        .order_by(ContentItem.score.desc().nulls_last(), ContentItem.collected_at.desc())
        .limit(limit)
    )
    return session.scalars(query).all()


def payload(item: ContentItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "title": item.title,
        "source": item.source.name,
        "format": item.format,
        "minutes": item.minutes,
        "topic": item.topic,
        "text": (item.excerpt or "")[:TEXT_CHARS],
    }


def fit_sentences(text: str, limit: int = MAX_CHARS) -> str:
    """Whole sentences that fit in `limit` chars ('' if not even the first one fits)."""
    if len(text) <= limit:
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    kept = ""
    for sentence in sentences:
        candidate = f"{kept} {sentence}".strip()
        if len(candidate) > limit:
            break
        kept = candidate
    return kept


def apply_summary(item: ContentItem, entry: dict[str, Any], now: datetime) -> bool:
    summary = entry.get("summary_pt")
    if not isinstance(summary, str):
        return False
    summary = fit_sentences(" ".join(summary.split()))
    if len(summary) < MIN_CHARS:
        return False  # empty, or one huge sentence: retried on the next run
    item.summary_pt = summary
    item.summarized_at = now
    return True


async def run_summarizer(
    session_factory: Callable[[], Session],
    *,
    stage: StageConfig,
    oauth_token: str,
    query_fn: QueryFn | None = None,
    now: datetime | None = None,
) -> BatchReport:
    return await run_item_batches(
        session_factory,
        stage_name=STAGE,
        stage=stage,
        system_prompt=load_prompt(PROMPT),
        schema=SCHEMA,
        select=select_for_summary,
        payload=payload,
        apply=apply_summary,
        oauth_token=oauth_token,
        query_fn=query_fn,
        now=now,
    )
