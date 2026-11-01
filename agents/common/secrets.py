"""Docker secrets used by the worker and the linkedin-search MCP server.

Kept dependency-free so MCP images can copy it without the API's stack.
"""

import os
from pathlib import Path

DEFAULT_OAUTH_TOKEN_FILE = "/run/secrets/claude_code_oauth_token"  # noqa: S105 - a path


class MissingSecretError(RuntimeError):
    pass


def read_secret_file(path: str | Path, *, label: str) -> str:
    try:
        value = Path(path).read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise MissingSecretError(f"{label} secret not readable at {path}") from exc
    if not value:
        raise MissingSecretError(f"{label} secret at {path} is empty")
    return value


def read_oauth_token() -> str:
    path = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN_FILE") or DEFAULT_OAUTH_TOKEN_FILE
    return read_secret_file(path, label="OAuth token")
