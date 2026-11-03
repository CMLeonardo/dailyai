"""Runs an AI stage over content_items in batches: one Claude call and one agent_runs row
per batch. A failing batch is recorded and skipped; its items are retried on the next run.
"""

import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from agents.common.claude import QueryFn, StructuredRunError, error_label, run_structured
from agents.common.config import StageConfig
from agents.common.usage import record_run
from api.models import ContentItem

logger = logging.getLogger("dailyai.batches")

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"
DEFAULT_BATCH_SIZE = 10
DEFAULT_MAX_ITEMS = 50

SelectFn = Callable[[Session, datetime, int], Sequence[ContentItem]]
PayloadFn = Callable[[ContentItem], dict[str, Any]]
ApplyFn = Callable[[ContentItem, dict[str, Any], datetime], bool]


@dataclass
class BatchReport:
    stage: str
    selected: int = 0
    batches: int = 0
    failed_batches: int = 0
    updated: int = 0


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8").strip()


def build_user_prompt(items: Sequence[dict[str, Any]]) -> str:
    return "Items (JSON data):\n" + json.dumps({"items": list(items)}, ensure_ascii=False)


async def run_item_batches(
    session_factory: Callable[[], Session],
    *,
    stage_name: str,
    stage: StageConfig,
    system_prompt: str,
    schema: dict[str, Any],
    select: SelectFn,
    payload: PayloadFn,
    apply: ApplyFn,
    oauth_token: str,
    query_fn: QueryFn | None = None,
    now: datetime | None = None,
) -> BatchReport:
    report = BatchReport(stage=stage_name)
    current = now or datetime.now(UTC)
    size = stage.batch_size or DEFAULT_BATCH_SIZE
    with session_factory() as session:
        items = list(select(session, current, stage.max_items or DEFAULT_MAX_ITEMS))
        report.selected = len(items)
        for start in range(0, len(items), size):
            batch = items[start : start + size]
            by_id = {item.id: item for item in batch}
            report.batches += 1
            started = datetime.now(UTC)
            kwargs: dict[str, Any] = {"query_fn": query_fn} if query_fn is not None else {}
            try:
                data, usage = await run_structured(
                    stage_name=stage_name,
                    stage=stage,
                    system_prompt=system_prompt,
                    prompt=build_user_prompt([payload(item) for item in batch]),
                    schema=schema,
                    oauth_token=oauth_token,
                    **kwargs,
                )
            except Exception as exc:  # one failing batch never stops the others
                report.failed_batches += 1
                label = error_label(exc)
                failed_usage = exc.usage if isinstance(exc, StructuredRunError) else None
                record_run(
                    session,
                    stage=stage_name,
                    model=stage.model,
                    started=started,
                    usage=failed_usage,
                    error=label,
                )
                session.commit()
                logger.warning("%s batch %s failed: %s", stage_name, report.batches, label)
                continue
            applied: set[int] = set()
            for entry in data.get("items") or []:
                if not isinstance(entry, dict):
                    continue
                entry_id = entry.get("id")
                if isinstance(entry_id, bool) or not isinstance(entry_id, int):
                    continue
                item = by_id.get(entry_id)  # ids outside the batch are ignored
                if item is None or item.id in applied:
                    continue
                if apply(item, entry, datetime.now(UTC)):
                    applied.add(item.id)
            report.updated += len(applied)
            record_run(session, stage=stage_name, model=stage.model, started=started, usage=usage)
            session.commit()
    return report
