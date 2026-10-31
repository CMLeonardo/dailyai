"""Smoke check: one minimal Agent SDK call on the Pro subscription, recorded in agent_runs.

Run inside the worker container:
    python -m agents.orchestrator.smoke
"""

import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKError, ResultError, ResultMessage, query
from sqlalchemy.orm import Session, sessionmaker

from agents.common.auth import ForbiddenApiKeyError, ensure_no_api_billing
from agents.common.config import StageConfig, load_agents_config
from agents.common.secrets import MissingSecretError, read_oauth_token
from api.db import get_engine
from api.log_masking import configure_logging
from api.models import AgentRun

logger = logging.getLogger("dailyai.smoke")

STAGE = "smoke"
PROMPT = "Responda apenas com a palavra: ok"

QueryFn = Callable[..., AsyncIterator[Any]]


def build_options(stage: StageConfig, oauth_token: str) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=stage.model,
        max_turns=stage.max_turns,
        tools=[],  # no built-in tools for the smoke call
        setting_sources=[],  # ignore any settings files (e.g. an apiKeyHelper)
        cwd="/tmp",  # noqa: S108 - read-only container; /tmp is the tmpfs scratch dir
        env={
            "CLAUDE_CODE_OAUTH_TOKEN": oauth_token,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_AGENT_SDK_CLIENT_APP": "dailyai-worker",
        },
    )


def _apply_usage(run: AgentRun, result: ResultMessage) -> None:
    usage: dict[str, Any] = result.usage or {}
    run.input_tokens = int(usage.get("input_tokens") or 0)
    run.output_tokens = int(usage.get("output_tokens") or 0)
    run.cache_read_tokens = int(usage.get("cache_read_input_tokens") or 0)
    run.cache_creation_tokens = int(usage.get("cache_creation_input_tokens") or 0)
    if result.total_cost_usd is not None:
        run.cost_usd = Decimal(str(result.total_cost_usd))


def _error_label(exc: BaseException) -> str:
    # Structured fields only: messages and stderr may carry sensitive data.
    parts = [type(exc).__name__]
    if isinstance(exc, ResultError):
        parts.append(exc.terminal_reason or exc.subtype or "unknown")
        if exc.api_error_status is not None:
            parts.append(str(exc.api_error_status))
    return ":".join(parts)[:200]


async def run_smoke(
    session_factory: Callable[[], Session],
    *,
    stage: StageConfig,
    oauth_token: str,
    query_fn: QueryFn = query,
) -> AgentRun:
    ensure_no_api_billing()
    with session_factory() as session:
        run = AgentRun(
            stage=STAGE, model=stage.model, status="running", started_at=datetime.now(UTC)
        )
        session.add(run)
        session.commit()
        try:
            result: ResultMessage | None = None
            async for message in query_fn(prompt=PROMPT, options=build_options(stage, oauth_token)):
                if isinstance(message, ResultMessage):
                    result = message
            if result is None:
                run.status, run.error = "error", "NoResultMessage"
            else:
                _apply_usage(run, result)
                if result.is_error:
                    run.status, run.error = "error", f"ResultMessage:{result.subtype}"[:200]
                else:
                    run.status = "success"
        except Exception as exc:  # record any failure; the smoke must always leave a row
            if not isinstance(exc, ClaudeSDKError):
                logger.exception("unexpected smoke failure")
            run.status, run.error = "error", _error_label(exc)
        run.finished_at = datetime.now(UTC)
        session.commit()
        session.refresh(run)
        session.expunge(run)
        return run


def main() -> int:
    configure_logging(os.environ.get("LOG_LEVEL") or "INFO")
    try:
        ensure_no_api_billing()
        stage = load_agents_config()[STAGE]
        token = read_oauth_token()
    except (ForbiddenApiKeyError, MissingSecretError) as exc:
        logger.error("%s", exc)
        return 1
    session_factory = sessionmaker(get_engine(), expire_on_commit=False)
    run = asyncio.run(run_smoke(session_factory, stage=stage, oauth_token=token))
    logger.info(
        "smoke %s: run_id=%s model=%s input_tokens=%s output_tokens=%s error=%s",
        run.status,
        run.id,
        run.model,
        run.input_tokens,
        run.output_tokens,
        run.error,
    )
    return 0 if run.status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
