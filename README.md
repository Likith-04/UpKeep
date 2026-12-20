# UPkeep

**UPkeep** is a Team Open-Source Dependency & Security Hub built incrementally for the Progress Software AI Engineering Intern assignment.

It combines data from three independent external providers:
- **PyPI JSON API** — package metadata and upstream repository discovery
- **OSV.dev API** — known security vulnerabilities for the installed version (bounded pagination, unknown severity preserved as `NULL`)
- **GitHub REST API** — upstream repository activity, maintenance metrics, and archived status (SSRF-safe fixed host)

> **Current Status:** `M10.2` **implementation complete & tested** (uncommitted, awaiting review — final feature milestone before M11 GCP deployment). **135 passing automated tests** (`120` backend pytest + `15` frontend Vitest), **`0` npm vulnerabilities**, **`0` pip-audit vulnerabilities** (runtime & dev, including `argon2-cffi`). Local Docker Compose stack runs at **`http://localhost:8080`** with database revision **`0006_demo_auth_sandbox`**, Google OAuth configured, and optional restricted demo login (`DEMO_LOGIN_ENABLED`).

---

## Architecture & Security Highlights

- **Frontend:** React 19, TypeScript 5.8, Vite 6, Tailwind CSS v4, React Router v7, Lucide React
- **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x, Psycopg 3, Alembic, Authlib, `argon2-cffi`, `httpx`, `packaging`
- **Database:** Native **PostgreSQL 18.4** locally (`upkeep_dev` / `upkeep_test`); containerized PostgreSQL 18 (`upkeep_compose`, `/var/lib/postgresql`); **Google Cloud SQL for PostgreSQL 18** target in M11
- **Auth, Demo Access & RBAC:** Google OAuth 2.0 / OIDC (`authlib`) is primary. Optional restricted **Demo Access** (`DEMO_LOGIN_ENABLED=false` by default) uses Argon2id-hashed `demo_credentials`, advisory-locked DB rate limiting, expiration/disable enforcement, and strict `organizations.is_demo` sandbox isolation (`UPkeep Demo Engineering`: `Backend Engineering`, `AI Engineering`, 7 accounts — no passwords in repo!). See [docs/operations.md](docs/operations.md) for provisioning & rotation commands.
- **Automation & Reliability:** Reusable scheduler service, protected `POST /api/internal/scans/run`, CLI runner (`python -m app.cli_scan`), atomic stale scan recovery, bounded OSV pagination (`MAX_OSV_PAGES=5`), structured JSON stdout logging with `X-Request-ID`
- **Containers & CI/CD:** Multi-stage `backend/Dockerfile` & `frontend/Dockerfile` (Nginx same-origin `/api/` proxy), `compose.yaml` (PG 18 `/var/lib/postgresql` layout, no host port `5432` collision), `.github/workflows/{ci,deploy}.yml` (WIF-guarded)

---

## Quick Start

### Option A — Local Native Development

**Backend (`http://localhost:8000`):**
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # set DATABASE_URL, TEST_DATABASE_URL, and optional Google OAuth / GitHub token
alembic upgrade head
alembic -x target=test upgrade head
uvicorn app.main:app --reload --port 8000
```

**Frontend (`http://localhost:5173`):**
```bash
cd frontend
npm ci
cp .env.example .env
npm run dev
```

### Option B — Containerized Stack (Docker Compose)

```bash
cp .env.example .env   # set local-only POSTGRES_PASSWORD and secrets
docker compose up --build
# Optional demo seed: docker compose --profile seed run --rm seed
```
- Frontend (with same-origin `/api/` proxy): `http://localhost:8080`
- Backend readiness: `http://localhost:8001/api/health/ready`

---

## Tests & Audits

```bash
cd backend && .venv/bin/pytest -q                           # 112 tests
npm --prefix frontend test -- --run                         # 12 tests
cd frontend && ./node_modules/.bin/tsc -b --noEmit && npm run build
npm --prefix frontend audit --omit=dev && npm --prefix frontend audit
```

---

## Documentation

- [UPkeep_DECISION_LOG.md](UPkeep_DECISION_LOG.md) — Technical decisions `DEC-001` through `DEC-042`
- [docs/architecture.md](docs/architecture.md) — System & data architecture
- [docs/workflow.md](docs/workflow.md) — Scan & processing workflow
- [docs/evaluation.md](docs/evaluation.md) — Verified test results, 11-case matrix & limitations
- [docs/security.md](docs/security.md) — RBAC permission matrix, OAuth/session/CSRF/SSRF controls
- [docs/operations.md](docs/operations.md) — Structured logging, scheduler, stale recovery, assessor onboarding
- [docs/deployment.md](docs/deployment.md) — GCP target architecture, WIF CI/CD, 3,000-user scaling & cost estimate
- [docs/ai-working-log.md](docs/ai-working-log.md) — Concise AI-assisted working log
- [backend/README.md](backend/README.md) — Backend API & CLI reference
