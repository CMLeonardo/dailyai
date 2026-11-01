"""Log formatter that masks tokens, keys and e-mails. Used by the API and the worker."""

import logging
import re

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]+"), "sk-ant-***"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "AIza***"),  # Google API keys
    (re.compile(r"([?&](?:key|api_key|access_token)=)[^&\s]+"), r"\1***"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/\-]+=*"), "Bearer ***"),
    (
        re.compile(r"(?i)\b([\w-]*(?:api[_-]?key|token|secret|password))(\s*[=:]\s*)[^\s,;]+"),
        r"\1\2***",
    ),
    (re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"), "***@***"),
)


def mask(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class MaskingFormatter(logging.Formatter):
    """Masks the fully formatted record, including tracebacks."""

    def format(self, record: logging.LogRecord) -> str:
        return mask(super().format(record))


LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(level: str = "INFO", *, capture: tuple[str, ...] = ()) -> None:
    """Install a single masked handler on the root logger.

    Loggers named in `capture` (e.g. uvicorn's) drop their own handlers and propagate
    to root, so their output is masked too.
    """
    handler = logging.StreamHandler()
    handler.setFormatter(MaskingFormatter(LOG_FORMAT))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    for name in capture:
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    # HTTP clients log full request URLs (query strings included) at INFO.
    for name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
