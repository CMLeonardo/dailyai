FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp

WORKDIR /app
COPY mcp-servers/youtube/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt \
    && useradd --system --uid 10001 --no-create-home app

# Log masking shared with the API (only this module is needed).
COPY apps/api/__init__.py apps/api/log_masking.py /app/api/
COPY mcp-servers/youtube/youtube_server /app/youtube_server

USER app
EXPOSE 8000
CMD ["python", "-m", "youtube_server.server"]
