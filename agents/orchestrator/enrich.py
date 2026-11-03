"""AI enrichment of collected items: triage, then summaries (both Haiku, Pro quota).

Run inside the worker container:
    python -m agents.orchestrator.enrich [--only triage|summarizer]
"""

import argparse
import asyncio
import logging
import os
import sys
from collections.abc import Sequence

from sqlalchemy.orm import sessionmaker

from agents.common.auth import ForbiddenApiKeyError, ensure_no_api_billing
from agents.common.batches import BatchReport
from agents.common.config import load_agents_config
from agents.common.secrets import MissingSecretError, read_oauth_token
from agents.summarizer.summarizer import STAGE as SUMMARIZER
from agents.summarizer.summarizer import run_summarizer
from agents.triage.triage import STAGE as TRIAGE
from agents.triage.triage import run_triage
from api.db import get_engine
from api.log_masking import configure_logging

logger = logging.getLogger("dailyai.enrich")


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Triage and summarize collected items.")
    parser.add_argument("--only", choices=[TRIAGE, SUMMARIZER])
    return parser.parse_args(argv)


async def _run(only: str | None, token: str) -> list[BatchReport]:
    config = load_agents_config()
    session_factory = sessionmaker(get_engine(), expire_on_commit=False)
    reports: list[BatchReport] = []
    if only in (None, TRIAGE):
        reports.append(await run_triage(session_factory, stage=config[TRIAGE], oauth_token=token))
    if only in (None, SUMMARIZER):
        reports.append(
            await run_summarizer(session_factory, stage=config[SUMMARIZER], oauth_token=token)
        )
    return reports


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging(os.environ.get("LOG_LEVEL") or "INFO")
    args = _parse_args(argv)
    try:
        ensure_no_api_billing()
        token = read_oauth_token()
    except (ForbiddenApiKeyError, MissingSecretError) as exc:
        logger.error("%s", exc)
        return 1
    reports = asyncio.run(_run(args.only, token))
    for r in reports:
        logger.info(
            "%s: selected=%s batches=%s failed_batches=%s updated=%s",
            r.stage,
            r.selected,
            r.batches,
            r.failed_batches,
            r.updated,
        )
    all_failed = any(r.batches and r.failed_batches == r.batches for r in reports)
    return 1 if all_failed else 0


if __name__ == "__main__":
    sys.exit(main())
