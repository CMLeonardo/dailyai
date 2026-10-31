"""Docker secrets used by the worker."""

import os

from api.config import read_secret

DEFAULT_OAUTH_TOKEN_FILE = "/run/secrets/claude_code_oauth_token"  # noqa: S105 - a path


class MissingSecretError(RuntimeError):
    pass


def read_oauth_token() -> str:
    path = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN_FILE") or DEFAULT_OAUTH_TOKEN_FILE
    try:
        token = read_secret(path)
    except OSError as exc:
        raise MissingSecretError(f"OAuth token secret not readable at {path}") from exc
    if not token:
        raise MissingSecretError(f"OAuth token secret at {path} is empty")
    return token
