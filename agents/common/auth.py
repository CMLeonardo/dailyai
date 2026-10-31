"""Guards that keep the worker on the Claude Pro subscription.

Claude Code picks ANTHROPIC_AUTH_TOKEN and ANTHROPIC_API_KEY ahead of
CLAUDE_CODE_OAUTH_TOKEN, so either one would silently move billing to the paid API.
"""

import os

FORBIDDEN_ENV_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


class ForbiddenApiKeyError(RuntimeError):
    pass


def ensure_no_api_billing() -> None:
    # Presence alone is forbidden, even if empty. Never include the value.
    present = [name for name in FORBIDDEN_ENV_VARS if name in os.environ]
    if present:
        raise ForbiddenApiKeyError(
            f"{', '.join(present)} is set; refusing to start (use CLAUDE_CODE_OAUTH_TOKEN)."
        )
