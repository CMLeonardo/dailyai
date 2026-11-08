"""Final curation (Opus by default, Sonnet via config): candidates -> ordered pill.

Up to MAX_ATTEMPTS curator calls; each invalid answer is sent back with its violations.
If the curator still breaks a rule, the deterministic repair produces the closest valid
pill. Every call is recorded in agent_runs.
"""

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from agents.common.batches import load_prompt
from agents.common.claude import QueryFn, StructuredRunError, error_label, run_structured
from agents.common.config import StageConfig
from agents.common.usage import record_run
from agents.curator.candidates import Candidate
from agents.validator.repair import repair
from agents.validator.rules import ANCHOR_MAX_MINUTES, Violation, fits_in_a_pill, validate
from api.labels import topic_label

logger = logging.getLogger("dailyai.curator")

STAGE = "curator"
PROMPT = "curator_v2.md"
MAX_ATTEMPTS = 3  # first answer + 2 reprocessings
MAX_REASON_CHARS = 200

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "reason_pt": {"type": "string"},
                },
                "required": ["id", "reason_pt"],
            },
        }
    },
    "required": ["items"],
}


@dataclass
class Selection:
    items: list[tuple[int, str]]  # (item id, reason in Portuguese), in reading order
    method: str  # curator | repaired
    attempts: int


def default_reason(candidate: Candidate) -> str:
    topic = topic_label(candidate.topic).lower()
    return f"Incluído para completar a pílula: destaque em {topic} (nota {candidate.score:g})."


def _parse(data: Mapping[str, Any]) -> list[tuple[int, str]]:
    parsed: list[tuple[int, str]] = []
    for entry in data.get("items") or []:
        if not isinstance(entry, dict):
            continue
        item_id, reason = entry.get("id"), entry.get("reason_pt")
        if isinstance(item_id, bool) or not isinstance(item_id, int):
            continue
        text = " ".join(reason.split())[:MAX_REASON_CHARS] if isinstance(reason, str) else ""
        parsed.append((item_id, text))
    return parsed


def build_prompt(
    candidates: Sequence[Candidate],
    history: Mapping[str, Any],
    feedback: Sequence[Mapping[str, Any]],
    previous: Sequence[int] | None = None,
    violations: Sequence[Violation] = (),
) -> str:
    payload: dict[str, Any] = {
        "candidates": [c.as_prompt() for c in candidates],
        "history": dict(history),
        "feedback": list(feedback),
    }
    if previous is not None:
        payload["previous_attempt"] = list(previous)
        payload["violations"] = [v.message for v in violations]
    return "Curation input (JSON data):\n" + json.dumps(payload, ensure_ascii=False)


async def curate(
    session: Session,
    candidates: Sequence[Candidate],
    *,
    history: Mapping[str, Any],
    stage: StageConfig,
    oauth_token: str,
    feedback: Sequence[Mapping[str, Any]] = (),
    query_fn: QueryFn | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Selection | None:
    too_long = [c for c in candidates if not fits_in_a_pill(c)]
    if too_long:  # longer than an anchor: they can never fit; don't offer them
        logger.info("%s candidates over %s min left out", len(too_long), ANCHOR_MAX_MINUTES)
        candidates = [c for c in candidates if fits_in_a_pill(c)]
    by_id = {c.id: c for c in candidates}
    system_prompt = load_prompt(PROMPT)
    kwargs: dict[str, Any] = {"query_fn": query_fn} if query_fn is not None else {}
    last: list[tuple[int, str]] = []
    violations: list[Violation] = []

    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = clock()
        prompt = build_prompt(
            candidates,
            history,
            feedback,
            previous=[i for i, _ in last] if attempt > 1 else None,
            violations=violations,
        )
        try:
            data, usage = await run_structured(
                stage_name=STAGE,
                stage=stage,
                system_prompt=system_prompt,
                prompt=prompt,
                schema=SCHEMA,
                oauth_token=oauth_token,
                **kwargs,
            )
        except Exception as exc:  # a failed call is recorded; the repair still has a chance
            usage_failed = exc.usage if isinstance(exc, StructuredRunError) else None
            record_run(
                session,
                stage=STAGE,
                model=stage.model,
                started=started,
                usage=usage_failed,
                error=error_label(exc),
            )
            session.commit()
            logger.warning("curator attempt %s failed: %s", attempt, error_label(exc))
            continue
        record_run(session, stage=STAGE, model=stage.model, started=started, usage=usage)
        session.commit()
        last = _parse(data)
        violations = validate([i for i, _ in last], by_id)
        if not violations:
            return Selection(items=last, method="curator", attempts=attempt)
        logger.info(
            "curator attempt %s broke rules: %s", attempt, ", ".join(v.code for v in violations)
        )

    fixed = repair([i for i, _ in last], by_id)
    if fixed is None:
        return None
    reasons = {i: r for i, r in last if r}
    return Selection(
        items=[(i, reasons.get(i) or default_reason(by_id[i])) for i in fixed],
        method="repaired",
        attempts=MAX_ATTEMPTS,
    )
