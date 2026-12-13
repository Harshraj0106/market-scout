FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

# deps first so code changes don't bust the layer cache
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY scout ./scout
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    SCOUT_PERSIST=true \
    SCOUT_DB=/data/scout.db \
    SCOUT_RUNS_DIR=/data/runs
RUN mkdir -p /data
VOLUME /data

EXPOSE 8000
CMD ["sh", "-c", "uvicorn scout.api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
