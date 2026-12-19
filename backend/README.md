# UPkeep Backend (M1 Foundation)

FastAPI backend for UPkeep V1. In M1 it exposes the root endpoint and application health check with CORS configured for the local Vite frontend.

> Database (PostgreSQL/SQLAlchemy/Alembic) and external provider integrations (PyPI, OSV.dev, GitHub) are intentionally **not** included in M1.

## Local Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Run the Server

```bash
uvicorn app.main:app --reload --port 8000
```

- Root endpoint: `http://localhost:8000/`
- Health endpoint: `http://localhost:8000/api/health`
- Interactive OpenAPI docs: `http://localhost:8000/docs`

## Run Tests

```bash
pytest -v
```
