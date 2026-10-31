FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp \
    CLAUDE_CONFIG_DIR=/tmp/.claude

WORKDIR /app
COPY agents/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt \
    && useradd --system --uid 10001 --no-create-home app

# The worker shares the schema (api.models) and DB helpers (api.db) with the API.
COPY apps/api /app/api
COPY agents /app/agents
COPY config /app/config

USER app
CMD ["python", "-m", "agents.orchestrator.main"]
