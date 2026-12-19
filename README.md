# UPkeep

**UPkeep** is a Team Open-Source Dependency & Security Hub built incrementally for the Progress Software AI Engineering Intern assignment.

V1 will deliver an end-to-end dependency monitoring workflow for Python (PyPI) packages, combining data from three independent external providers:

- **PyPI JSON API** — package metadata and upstream repository discovery *(planned M3)*
- **OSV.dev API** — known security vulnerabilities for the installed version *(planned M4)*
- **GitHub REST API** — upstream repository activity and maintenance signals *(planned M5)*

> **Current Status:** `M7 — Complete frontend integration` **complete and verified** (awaiting Git commit/push confirmation). All 6 dashboard routes (`Overview`, `Dependencies`, `Dependency Details`, `Security`, `Activity`, `Settings`) are connected end-to-end to FastAPI, PostgreSQL 18.4, PyPI, OSV.dev, and GitHub, with **111 passing automated tests** (75 unit + 11 DB integration + 14 API/scan/workspace integration + 11 frontend). Google OAuth/RBAC and containerization come next.

---

## Implemented Endpoints (through M2)

| Method & Path | Purpose | Status |
| --- | --- | --- |
| `GET /` | API welcome & running status | `200` |
| `GET /api/health` | Database-independent process liveness | `200` |
| `GET /api/health/ready` | Lightweight PostgreSQL readiness probe (`SELECT 1`) | `200` / `503` |
| `POST /api/dependencies` | Register & normalize a Python dependency *(dev/test workspace only)* | `201` / `409` / `422` / `403` / `503` |
| `GET /api/dependencies` | Paginated listing (`limit` 1..100, `offset` >= 0) *(dev/test workspace only)* | `200` / `422` / `403` / `503` |
| `GET /api/dependencies/{dependency_id}` | Fetch single dependency *(dev/test workspace only)* | `200` / `404` / `422` / `403` / `503` |
| `POST /api/dependencies/{dependency_id}/scans` | Trigger synchronous 3-provider scan *(dev/test workspace only)* | `201` / `409` / `404` / `403` / `503` |
| `GET /api/dependencies/{dependency_id}/scans` | Paginated scan history *(dev/test workspace only)* | `200` / `404` / `422` / `403` / `503` |
| `GET /api/dependencies/{dependency_id}/scans/latest` | Latest scan, normalized data & health indicators *(dev/test workspace only)* | `200` / `404` / `403` / `503` |
| `GET /api/workspace/summary` | Workspace overview metrics & 5 recent scans *(dev/test workspace only)* | `200` / `403` / `503` |
| `GET /api/workspace/security` | Paginated latest-scan security findings (`severity` incl. `UNKNOWN`) | `200` / `403` / `503` |
| `GET /api/workspace/activity` | Paginated historical scan timeline & provider outcomes | `200` / `403` / `503` |
| `GET /api/dependencies/{dependency_id}/scans/{scan_id}` | Specific scan, normalized data & health indicators *(dev/test workspace only)* | `200` / `404` / `422` / `403` / `503` |

> Dependency endpoints use a **temporary controlled development workspace** and fail closed (`403`) outside `development`/`test` environments. Authentication and RBAC are out of scope for V1.

---

## Technology Stack

| Layer | Implemented (through M2) | Planned Later |
| --- | --- | --- |
| Frontend | React 19, TypeScript 5.8, Vite 6, Tailwind CSS v4 (`@tailwindcss/vite`), Lucide React | Dashboard integration (M7); Firebase Hosting (production) |
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, SQLAlchemy 2.x, Psycopg 3, Alembic, `packaging` | `httpx` provider clients (M3–M5); Dockerized FastAPI on Cloud Run (production) |
| Database | Native local **PostgreSQL 18.4** (`upkeep_dev` & `upkeep_test`, 8 tables, `ON DELETE RESTRICT`) | PG service container (CI); **Google Cloud SQL for PostgreSQL 18** (production) |
| Testing | `pytest` (unit, DB integration, API integration), Vitest 4 + React Testing Library + `jsdom` | Mocked provider/workflow tests (M3–M6) |
| Version Control | Git + GitHub (`main` tracking `origin/main`) | GitHub Actions CI/CD |

---

## Local Development Setup

### 1. Local PostgreSQL 18 Databases
Requires native PostgreSQL 18 running on `localhost:5432` with least-privilege roles and `PUBLIC` revoked:
- `upkeep_dev` owned by `upkeep_dev_user`
- `upkeep_test` owned by `upkeep_test_user`

Copy `backend/.env.example` to `backend/.env` and fill in both URLs (never commit `backend/.env`).

### 2. Backend (`http://localhost:8000`)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head                                                # upkeep_dev (forward-only!)
alembic -x target=test upgrade head                                 # upkeep_test (strict guard)
psql -h localhost -p 5432 -U upkeep_dev_user -d upkeep_dev -f ../database/seed.sql
uvicorn app.main:app --reload --port 8000
```

Run tests by tier:
```bash
cd backend
source .venv/bin/activate
pytest -m "not integration" -v            # 47 offline unit tests
pytest -m "integration and not api" -v    # 11 real PostgreSQL 18 integration tests
pytest -m api -v                          # 7 API integration tests (upkeep_test)
```

### 3. Frontend (`http://localhost:5173`)

```bash
cd frontend
npm ci
cp .env.example .env
npm run dev
```

Frontend verification:
```bash
cd frontend
npm test            # Vitest 4 + React Testing Library (8 tests)
npm run typecheck   # TypeScript check (tsc -b --noEmit)
npm run build       # TypeScript check + Vite production build
```

---

## Repository Structure (as of M2 Final Completion)

```text
UpKeep/
├── frontend/               # React + TypeScript + Vite + Tailwind CSS v4
├── backend/
│   ├── app/
│   │   ├── api/routes/{health.py,dependencies.py}
│   │   ├── core/config.py
│   │   ├── database/{base.py,session.py}
│   │   ├── models/         # 8 SQLAlchemy 2.x models (ON DELETE RESTRICT)
│   │   ├── repositories/dependency_repository.py
│   │   ├── schemas/{health.py,dependency.py}
│   │   ├── services/dependency_service.py
│   │   └── main.py
│   ├── tests/{conftest.py,test_health.py,test_config.py,test_dependency_service.py,test_database_integration.py,test_api_integration.py}
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── .env.example
├── database/
│   ├── migrations/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/{0001_initial_schema.py,0002_dependency_identity_and_history_constraints.py}
│   ├── queries/dependency_summary.sql
│   └── seed.sql
├── docs/{architecture.md,workflow.md,evaluation.md}
├── UPkeep_DECISION_LOG.md
├── .gitignore
└── README.md
```

---

## V1 Milestone Roadmap

- [x] **M0** — Project inspection and setup *(pushed: `dc8775b`)*
- [x] **M1** — Basic application foundation *(pushed: `438a046`)*
- [x] **M2** — Database foundation & core dependency APIs *(pushed: `b8e129c`)*
- [x] **M3–M6** — PyPI, OSV.dev, GitHub integrations, health indicators & scan orchestration *(pushed: `b8e129c`)*
- [x] **M7** — Complete frontend integration *(current checkpoint)*
- [ ] **M8** — Auth, validation, containerization & deployment prep

---

## Documentation

- [Architecture](docs/architecture.md)
- [Workflow](docs/workflow.md)
- [Evaluation & Test Tracking](docs/evaluation.md)
- [Technical Decision Log](UPkeep_DECISION_LOG.md)
- [Backend Setup Notes](backend/README.md)
