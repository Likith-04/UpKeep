# UPkeep

**UPkeep** is a Team Open-Source Dependency & Security Hub built incrementally for the Progress Software AI Engineering Intern assignment.

V1 will deliver an end-to-end dependency monitoring workflow for Python (PyPI) packages, combining data from three independent external providers:

- **PyPI JSON API** — package metadata and upstream repository discovery *(planned M3)*
- **OSV.dev API** — known security vulnerabilities for the installed version *(planned M4)*
- **GitHub REST API** — upstream repository activity and maintenance signals *(planned M5)*

> **Current Status:** `M1 — Basic application foundation` complete (awaiting Git commit/push confirmation). FastAPI backend and React + TypeScript + Tailwind CSS v4 frontend communicate over `GET /api/health`. Database and provider integrations start in `M2`.

---

## V1 Scope

### Included in V1
- Basic React + TypeScript + Vite dashboard connected to FastAPI *(M1 — done)*
- Register a Python package name and installed version *(M2+)*
- Trigger a synchronous backend scan across PyPI, OSV.dev, and GitHub *(M3–M6)*
- Persist **raw provider responses** separately from **normalized application data** in PostgreSQL (Supabase PostgreSQL, managed via Alembic migrations) *(M2–M6)*
- Preserve partial scan results when one or more external providers fail *(M3–M6)*
- Compute transparent, heuristic dependency health indicators *(M6)*
- Display results, provider statuses, and scan history in the dashboard *(M7)*

### Explicitly Out of Scope for V1
- Authentication, organizations, teams, and RBAC roles
- Scheduled scans, email/Slack alerts, or automated PRs
- AI-generated explanations
- Redis, Kafka, Celery, Kubernetes, microservices, or billing

---

## Technology Stack

| Layer | Implemented in M1 | Planned Later (M2–M7) |
| --- | --- | --- |
| Frontend | React 19, TypeScript 5.8, Vite 6, Tailwind CSS v4 (`@tailwindcss/vite`), Lucide React | Selective shadcn/ui components if needed |
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings` | SQLAlchemy, Alembic, `httpx` provider clients |
| Database | — | PostgreSQL (Supabase PostgreSQL) + Alembic |
| Testing | `pytest` + `TestClient`, Vitest + React Testing Library + `jsdom` | Mocked provider/workflow integration tests |
| Version Control | Git + GitHub (`main` tracking `origin/main`) | Milestone-gated commits |

---

## Local Development Setup

Run the backend and frontend in **two separate terminals**.

### Terminal 1 — Backend (`http://localhost:8000`)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Endpoints (M1):
- Root: `http://localhost:8000/`
- Health check: `http://localhost:8000/api/health`
- OpenAPI docs: `http://localhost:8000/docs`

Run backend tests:
```bash
cd backend
source .venv/bin/activate
pytest -v
```

### Terminal 2 — Frontend (`http://localhost:5173`)

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Frontend verification commands:
```bash
cd frontend
npm test            # Vitest + React Testing Library
npm run typecheck   # TypeScript check (tsc -b --noEmit)
npm run build       # TypeScript check + Vite production build
```

---

## Repository Structure (as of M1)

```text
UpKeep/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── common/{LoadingState,StatusIndicator}.tsx
│   │   │   └── layout/{AppLayout,Header,Sidebar}.tsx
│   │   ├── pages/Dashboard.tsx
│   │   ├── services/{api.ts,api.test.ts}
│   │   ├── types/health.ts
│   │   ├── test/setup.ts
│   │   ├── hooks/          (reserved)
│   │   ├── lib/            (reserved)
│   │   ├── App.tsx
│   │   ├── App.test.tsx
│   │   ├── index.css
│   │   └── main.tsx
│   ├── .env.example
│   ├── package.json
│   └── vite.config.ts
├── backend/
│   ├── app/
│   │   ├── api/routes/health.py
│   │   ├── core/config.py
│   │   ├── schemas/health.py
│   │   ├── main.py
│   │   └── {database,models,repositories,services/providers}/ (reserved)
│   ├── tests/{conftest.py,test_health.py}
│   ├── .env.example
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── README.md
├── database/migrations/    (reserved for M2)
├── docs/
│   ├── architecture.md
│   ├── workflow.md
│   └── evaluation.md
├── UPkeep_DECISION_LOG.md
├── .gitignore
└── README.md
```

---

## V1 Milestone Roadmap

- [x] **M0** — Project inspection and setup *(pushed: `dc8775b`)*
- [x] **M1** — Basic application foundation *(current checkpoint)*
- [ ] **M2** — Database foundation (PostgreSQL, SQLAlchemy models, Alembic migrations)
- [ ] **M3** — PyPI integration
- [ ] **M4** — OSV.dev integration
- [ ] **M5** — GitHub REST API integration
- [ ] **M6** — Complete dependency scan workflow & health indicators
- [ ] **M7** — Frontend integration & dashboard
- [ ] **M8** — V1 validation & documentation finalization

---

## Documentation

- [Architecture](docs/architecture.md)
- [Workflow](docs/workflow.md)
- [Evaluation & Test Tracking](docs/evaluation.md)
- [Technical Decision Log](UPkeep_DECISION_LOG.md)
- [Backend Setup Notes](backend/README.md)
