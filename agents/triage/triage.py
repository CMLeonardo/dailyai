"""Triage (Haiku): relevance, topic, level, language and score 0-10 for each new item."""

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.common.batches import BatchReport, load_prompt, run_item_batches
from agents.common.claude import QueryFn
from agents.common.config import StageConfig
from api.models import ContentItem

STAGE = "triage"
PROMPT = "triage_v1.md"
WINDOW_DAYS = 3  # items collected on missed days are still triaged
TEXT_CHARS = 1500  # excerpt sent per item; titles carry most of the signal

# The five topics of docs/negocio/negocio.md ("Temas e fontes").
TOPICS = (
    "ai_evolution",
    "ai_agents",
    "software_engineering",
    "software_development",
    "emerging_methods",
)
LEVELS = ("basic", "intermediate", "advanced")
LANGUAGES = ("en", "pt", "other")

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "relevant": {"type": "boolean"},
                    "topic": {"type": "string", "enum": list(TOPICS)},
                    "level": {"type": "string", "enum": list(LEVELS)},
                    "language": {"type": "string", "enum": list(LANGUAGES)},
                    "score": {"type": "number", "minimum": 0, "maximum": 10},
                },
                "required": ["id", "relevant", "language", "score"],
            },
        }
    },
    "required": ["items"],
}


def select_for_triage(session: Session, now: datetime, limit: int) -> Sequence[ContentItem]:
    query = (
        select(ContentItem)
        .where(
            ContentItem.triaged_at.is_(None),
            ContentItem.collected_at >= now - timedelta(days=WINDOW_DAYS),
        )
        .order_by(ContentItem.collected_at.desc(), ContentItem.id)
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
        "text": (item.excerpt or "")[:TEXT_CHARS],
    }


def _valid_enum(value: Any, allowed: tuple[str, ...]) -> str | None:
    return value if isinstance(value, str) and value in allowed else None


def apply_triage(item: ContentItem, entry: dict[str, Any], now: datetime) -> bool:
    """Validates one model answer; invalid answers leave the item untriaged (retried later)."""
    relevant = entry.get("relevant")
    score = entry.get("score")
    language = _valid_enum(entry.get("language"), LANGUAGES)
    topic = _valid_enum(entry.get("topic"), TOPICS)
    level = _valid_enum(entry.get("level"), LEVELS)
    if not isinstance(relevant, bool) or language is None:
        return False
    if isinstance(score, bool) or not isinstance(score, int | float) or not 0 <= score <= 10:
        return False
    if relevant and (topic is None or level is None):
        return False
    item.relevant = relevant
    item.topic = topic
    item.level = level
    item.language = language
    item.score = round(float(score), 1)
    item.triaged_at = now
    return True


async def run_triage(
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
        select=select_for_triage,
        payload=payload,
        apply=apply_triage,
        oauth_token=oauth_token,
        query_fn=query_fn,
        now=now,
    )
