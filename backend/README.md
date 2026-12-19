# UPkeep Backend (`0.2.0`)

FastAPI backend with PostgreSQL 18.4, SQLAlchemy 2.x, Psycopg 3, Alembic (`../database/migrations`, head `0004_auth_rbac_and_settings`), Authlib Google OIDC, RBAC, automated scan scheduling, stale scan recovery, and structured JSON logging.

## Setup & Migrations

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt      # runtime-only Docker image uses requirements.txt
cp .env.example .env
alembic upgrade head                     # upkeep_dev (forward-only)
alembic -x target=test upgrade head      # upkeep_test (strict guard)
uvicorn app.main:app --reload --port 8000
```

## API Endpoints

- **Health:** `GET /`, `GET /api/health` (liveness), `GET /api/health/ready` (DB readiness)
- **Auth:** `GET /api/auth/google/login`, `GET /api/auth/google/callback`, `GET /api/auth/me`, `POST /api/auth/logout` *(CSRF)*
- **Orgs & RBAC:** `POST /api/orgs`, `POST /api/orgs/active`, `GET/POST /api/orgs/{org_id}/teams`, `GET/POST /api/orgs/{org_id}/members`, `PATCH /api/orgs/{org_id}/settings`
- **Workspace:** `GET /api/workspace/{summary,security,activity}`
- **Dependencies:** `POST /api/dependencies` *(Admin/Manager + CSRF)*, `GET /api/dependencies`, `GET /api/dependencies/{id}`
- **Scans:** `POST /api/dependencies/{id}/scans` *(Admin/Manager + CSRF)*, `GET /api/dependencies/{id}/scans`, `GET /api/dependencies/{id}/scans/latest`, `GET /api/dependencies/{id}/scans/{scan_id}`
- **Internal Scheduler:** `POST /api/internal/scans/run` *(requires `X-Scheduler-Secret`; `503` if unset, `403` if invalid)*

## CLI Utilities

```bash
.venv/bin/python -m app.cli_scan                                              # Run one bounded scheduled batch + stale recovery
.venv/bin/python -m app.cli_assessor --email user@example.com --org-slug local-workspace --team-slug default --role member
```

## Tests

```bash
.venv/bin/pytest -q
```
