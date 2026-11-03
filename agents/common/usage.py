"""Claude usage of one stage execution and its agent_runs row."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from api.models import AgentRun


@dataclass
class StageUsage:
    """Claude usage of one call, recorded in agent_runs."""

    stage: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    cost_usd: float | None = None


def record_run(
    session: Session,
    *,
    stage: str,
    model: str,
    started: datetime,
    usage: StageUsage | None = None,
    error: str | None = None,
) -> AgentRun:
    """Add one agent_runs row (success when `error` is None). The caller commits."""
    run = AgentRun(
        stage=stage,
        model=model,
        status="error" if error else "success",
        started_at=started,
        finished_at=datetime.now(UTC),
        error=error[:200] if error else None,
    )
    if usage is not None:
        run.input_tokens = usage.input_tokens
        run.output_tokens = usage.output_tokens
        run.cache_read_tokens = usage.cache_read_tokens
        run.cache_creation_tokens = usage.cache_creation_tokens
        run.cost_usd = Decimal(str(usage.cost_usd)) if usage.cost_usd is not None else None
    session.add(run)
    return run
