# UPkeep Backend (M3–M6 Complete Intelligence Engine)

FastAPI backend for UPkeep V1 with:
- Native local PostgreSQL 18.4, SQLAlchemy 2.x, Psycopg 3, Alembic (`../database/migrations`, head `0003_scan_lock_and_archived`)
- Isolated external providers (`app/services/providers/`): **PyPI JSON API**, **OSV.dev API**, **GitHub REST API** (fixed hosts, `follow_redirects=False`, bounded streaming sizes, retries, token redaction)
- Two-phase synchronous scan orchestration (`app/services/scan_service.py`) with partial unique index lock preventing overlapping scans
- Explainable dimension-level health indicators (`app/services/health_evaluator.py`)

## Local Setup & Migrations

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set DATABASE_URL, TEST_DATABASE_URL, and optional GITHUB_TOKEN
alembic upgrade head                                                # upkeep_dev (forward-only)
alembic -x target=test upgrade head                                 # upkeep_test (strict guard)
psql -h localhost -p 5432 -U upkeep_dev_user -d upkeep_dev -f ../database/seed.sql
uvicorn app.main:app --reload --port 8000
```

## Endpoints

- `GET /` — API welcome & status
- `GET /api/health` — database-independent liveness
- `GET /api/health/ready` — PostgreSQL readiness probe (`200` / `503`)
- `POST /api/dependencies` — register & normalize dependency *(dev/test workspace only)*
- `GET /api/dependencies` — paginated dependency list *(dev/test workspace only)*
- `GET /api/dependencies/{dependency_id}` — dependency detail *(dev/test workspace only)*
- `POST /api/dependencies/{dependency_id}/scans` — trigger 3-provider scan *(dev/test workspace only)*
- `GET /api/dependencies/{dependency_id}/scans` — paginated scan history *(dev/test workspace only)*
- `GET /api/dependencies/{dependency_id}/scans/latest` — latest scan + normalized data + health indicators
- `GET /api/dependencies/{dependency_id}/scans/{scan_id}` — specific scan + normalized data + health indicators

## Run Tests by Tier

```bash
pytest -m "not integration" -v            # 73 offline unit tests
pytest -m "integration and not api" -v    # 11 PostgreSQL 18 integration tests (upkeep_test)
pytest -m api -v                          # 13 API & scan integration tests (upkeep_test)
```
