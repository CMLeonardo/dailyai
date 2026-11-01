FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp \
    CLAUDE_CONFIG_DIR=/tmp/.claude

WORKDIR /app
COPY mcp-servers/linkedin-search/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt \
    && useradd --system --uid 10001 --no-create-home app

# Shared pieces: log masking, the paid-API guard and the OAuth secret reader.
COPY apps/api/__init__.py apps/api/log_masking.py /app/api/
COPY agents/__init__.py /app/agents/
COPY agents/common/__init__.py agents/common/auth.py agents/common/secrets.py /app/agents/common/
COPY agents/prompts/linkedin_search_v2.md /app/prompts/
COPY mcp-servers/linkedin-search/linkedin_server /app/linkedin_server

USER app
EXPOSE 8000
CMD ["python", "-m", "linkedin_server.server"]
