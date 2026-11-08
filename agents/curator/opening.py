"""Opening paragraph of the pill (Sonnet), in Brazilian Portuguese. Optional by design."""

import json
import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from agents.common.batches import load_prompt
from agents.common.claude import QueryFn, StructuredRunError, error_label, run_structured
from agents.common.config import StageConfig
from agents.common.usage import record_run
from agents.curator.candidates import Candidate
from agents.summarizer.summarizer import fit_sentences

logger = logging.getLogger("dailyai.opening")

STAGE = "opening"
PROMPT = "opening_v1.md"
MAX_CHARS = 600
MIN_CHARS = 40

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"opening_pt": {"type": "string"}},
    "required": ["opening_pt"],
}


async def write_opening(
    session: Session,
    items: Sequence[Candidate],
    *,
    stage: StageConfig,
    oauth_token: str,
    query_fn: QueryFn | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> str | None:
    """Opening text, or None when the call fails (the pill is still delivered)."""
    payload = [
        {
            "title": c.title,
            "format": c.format,
            "minutes": c.minutes,
            "topic": c.topic,
            "summary_pt": c.summary,
        }
        for c in items
    ]
    kwargs: dict[str, Any] = {"query_fn": query_fn} if query_fn is not None else {}
    started = clock()
    try:
        data, usage = await run_structured(
            stage_name=STAGE,
            stage=stage,
            system_prompt=load_prompt(PROMPT),
            prompt="Pill items (JSON data):\n" + json.dumps({"items": payload}, ensure_ascii=False),
            schema=SCHEMA,
            oauth_token=oauth_token,
            **kwargs,
        )
    except Exception as exc:
        failed_usage = exc.usage if isinstance(exc, StructuredRunError) else None
        record_run(
            session,
            stage=STAGE,
            model=stage.model,
            started=started,
            usage=failed_usage,
            error=error_label(exc),
        )
        session.commit()
        logger.warning("opening failed: %s", error_label(exc))
        return None
    record_run(session, stage=STAGE, model=stage.model, started=started, usage=usage)
    session.commit()
    text = data.get("opening_pt")
    if not isinstance(text, str):
        return None
    opening = fit_sentences(" ".join(text.split()), MAX_CHARS)
    return opening if len(opening) >= MIN_CHARS else None
