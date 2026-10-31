"""Worker entrypoint. Refuses to start if paid-API credentials are present.

The app must run on the Claude Pro subscription (CLAUDE_CODE_OAUTH_TOKEN).
"""

import logging
import os
import signal
import sys
import threading
from types import FrameType

from agents.common.auth import ForbiddenApiKeyError, ensure_no_api_billing
from api.log_masking import configure_logging

logger = logging.getLogger("dailyai.worker")


def run(stop_event: threading.Event) -> None:
    ensure_no_api_billing()
    logger.info("ok")
    stop_event.wait()
    logger.info("stopping")


def main() -> int:
    configure_logging(os.environ.get("LOG_LEVEL") or "INFO")
    stop_event = threading.Event()

    def _stop(_signum: int, _frame: FrameType | None) -> None:
        stop_event.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        run(stop_event)
    except ForbiddenApiKeyError as exc:
        logger.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
