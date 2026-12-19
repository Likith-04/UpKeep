# syntax=docker/dockerfile:1
# Build from repository root so Alembic migrations in database/migrations/ are included:
#   docker build -f backend/Dockerfile -t upkeep-backend .
# For Google Cloud Run (linux/amd64) from Apple Silicon:
#   docker buildx build --platform linux/amd64 -f backend/Dockerfile -t <image> --push .

FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /build
COPY backend/requirements.txt ./requirements.txt
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000

RUN groupadd --system upkeep && useradd --system --gid upkeep --home /workspace upkeep

WORKDIR /workspace/backend

COPY --from=builder /opt/venv /opt/venv
COPY --chown=upkeep:upkeep backend/app ./app
COPY --chown=upkeep:upkeep backend/alembic.ini ./alembic.ini
COPY --chown=upkeep:upkeep database/migrations /workspace/database/migrations

USER upkeep

EXPOSE 8000

# Migrations run as an explicit one-shot step (Compose `migrate` service / Cloud Run Job),
# never automatically inside every application replica startup.
# `--no-access-log` prevents Uvicorn from logging raw query strings (e.g. OAuth code/state);
# FastAPI middleware emits structured JSON logs with `request.url.path` only.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
