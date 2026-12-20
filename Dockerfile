# syntax=docker/dockerfile:1
# Single-origin production Dockerfile for Google Cloud Run (M11):
#   - Stage 1 builds the React/Vite SPA with same-origin API requests (VITE_API_BASE_URL="")
#   - Stage 2 installs runtime-only Python dependencies (no pytest/dev tooling)
#   - Stage 3 packages FastAPI + compiled SPA + Alembic migrations under non-root user
#
# Local build:
#   docker build -f Dockerfile -t upkeep-prod .
# Cloud Run (linux/amd64) build from Apple Silicon:
#   docker buildx build --platform linux/amd64 -f Dockerfile -t <image> --push .

FROM node:22-alpine AS frontend-builder

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# Same-origin API calls so HttpOnly SameSite=Lax Secure session cookies work natively.
ENV VITE_API_BASE_URL=""
RUN npm run build

FROM python:3.12-slim AS backend-builder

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
    PORT=8080 \
    STATIC_DIR=/workspace/frontend/dist

RUN groupadd --system upkeep && useradd --system --gid upkeep --home /workspace upkeep

WORKDIR /workspace/backend

COPY --from=backend-builder /opt/venv /opt/venv
COPY --chown=upkeep:upkeep backend/app ./app
COPY --chown=upkeep:upkeep backend/alembic.ini ./alembic.ini
COPY --chown=upkeep:upkeep database/migrations /workspace/database/migrations
COPY --from=frontend-builder --chown=upkeep:upkeep /frontend/dist /workspace/frontend/dist

USER upkeep

EXPOSE 8080

# Migrations run as an explicit Cloud Run Job (`alembic upgrade head`), never on replica startup.
# `--no-access-log` prevents Uvicorn from logging raw OAuth callback query strings (?code=&state=).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
