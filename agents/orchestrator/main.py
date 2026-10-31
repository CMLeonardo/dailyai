"""Worker entrypoint. Refuses to start if ANTHROPIC_API_KEY is present.

The app must run on the Claude Pro subscription (CLAUDE_CODE_OAUTH_TOKEN). If an API key
is present in the environment, the SDK could silently switch billing to the paid API.
"""

import logging
import os
import signal
import sys
import threading
from types import FrameType

FORBIDDEN_ENV_VAR = "ANTHROPIC_API_KEY"

logger = logging.getLogger("dailyai.worker")


class ForbiddenApiKeyError(RuntimeError):
    pass


def ensure_no_api_key() -> None:
    # Presence alone is forbidden, even if empty. Never log the value.
    if FORBIDDEN_ENV_VAR in os.environ:
        raise ForbiddenApiKeyError(
            f"{FORBIDDEN_ENV_VAR} is set; refusing to start (use CLAUDE_CODE_OAUTH_TOKEN)."
        )


def run(stop_event: threading.Event) -> None:
    ensure_no_api_key()
    logger.info("ok")
    stop_event.wait()
    logger.info("stopping")


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL") or "INFO",
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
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
