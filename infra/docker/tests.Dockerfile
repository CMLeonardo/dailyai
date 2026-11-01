FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    RUFF_CACHE_DIR=/tmp/ruff_cache \
    MYPY_CACHE_DIR=/tmp/mypy_cache \
    CLAUDE_CONFIG_DIR=/tmp/.claude

WORKDIR /app
COPY apps/api/requirements.txt /tmp/api-requirements.txt
COPY agents/requirements.txt /tmp/agents-requirements.txt
COPY mcp-servers/feeds/requirements.txt /tmp/feeds-requirements.txt
COPY mcp-servers/youtube/requirements.txt /tmp/youtube-requirements.txt
COPY mcp-servers/linkedin-search/requirements.txt /tmp/linkedin-requirements.txt
COPY requirements-dev.txt /tmp/dev-requirements.txt
RUN pip install -r /tmp/api-requirements.txt -r /tmp/agents-requirements.txt \
        -r /tmp/feeds-requirements.txt -r /tmp/youtube-requirements.txt \
        -r /tmp/linkedin-requirements.txt -r /tmp/dev-requirements.txt \
    && useradd --system --uid 10001 --create-home app

COPY pyproject.toml /app/
COPY apps /app/apps
COPY agents /app/agents
COPY mcp-servers /app/mcp-servers
COPY config /app/config
COPY tests /app/tests

USER app
CMD ["pytest", "-v", "-p", "no:cacheprovider"]
