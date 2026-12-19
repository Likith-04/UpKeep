# UPkeep V1 Architecture

UPkeep V1 uses a straightforward **two-tier architecture** designed to stay maintainable, testable, and easy to explain without distributed infrastructure.

## Implemented M1 Component Architecture

As of **M1**, only the frontend foundation, backend foundation, and REST health check are implemented (database and external providers start in M2–M5):

```mermaid
flowchart LR
    Browser["User (Browser)\nhttp://localhost:5173"] --> App["App.tsx\n(state: loading | connected | disconnected)"]
    App --> Layout["AppLayout\nSidebar + Header (StatusIndicator)"]
    App --> Dash["Dashboard.tsx\nWelcome + Backend Connection + Retry + Empty Workspace"]
    App --> ApiSvc["services/api.ts\nfetchBackendHealth() + AbortController (5s)"]
    ApiSvc -->|"GET /api/health\n(CORS: http://localhost:5173)"| FastAPI["FastAPI (app/main.py)\ncreate_app() + Exception Handlers"]
    FastAPI --> Config["core/config.py\npydantic-settings (Settings)"]
    FastAPI --> Root["GET /\nRootResponse"]
    FastAPI --> HealthRoute["api/routes/health.py\nGET /api/health -> HealthResponse"]
```

### Active M1 Files
- **Frontend (`frontend/src/`):** `App.tsx`, `main.tsx`, `index.css` (Tailwind v4), `types/health.ts`, `services/api.ts`, `pages/Dashboard.tsx`, `components/layout/{AppLayout,Header,Sidebar}.tsx`, `components/common/{LoadingState,StatusIndicator}.tsx`
- **Backend (`backend/app/`):** `main.py`, `core/config.py`, `schemas/health.py`, `api/routes/health.py`

---

## Target V1 Architecture (Full Blueprint)

```mermaid
flowchart LR
    User["User (Browser)"] --> FE["Frontend\nReact + TypeScript + Vite\nTailwind CSS"]
    FE -->|"REST JSON (/api/...)"| BE["Backend\nFastAPI + Pydantic\nSQLAlchemy + httpx"]

    subgraph Providers["External API Providers (Backend-Only)"]
        PyPI["PyPI JSON API\nGET /pypi/{pkg}/json"]
        OSV["OSV.dev API\nPOST /v1/query"]
        GH["GitHub REST API\nGET /repos/{owner}/{repo}"]
    end

    BE --> PyPI
    BE --> OSV
    BE --> GH
    BE -->|"Alembic-managed schema"| DB[("PostgreSQL\n(Supabase PostgreSQL)")]
```

## Layer Responsibilities

### Frontend (`frontend/`)
- Renders the dashboard, add-dependency form, dependency details view, and scan history.
- Performs client-side input validation and displays loading, empty, error, and partial-failure states.
- Communicates **only** with the FastAPI backend via REST endpoints — never directly with PyPI, OSV.dev, or GitHub.

### Backend (`backend/app/`)
| Module | Responsibility |
| --- | --- |
| `api/routes/` | Thin FastAPI HTTP route handlers and request/response wiring |
| `core/` | Environment settings, logging, and shared configuration |
| `database/` | SQLAlchemy engine/session management (migrations live in `database/migrations/`) |
| `models/` | SQLAlchemy ORM table definitions |
| `schemas/` | Pydantic validation and response DTOs |
| `repositories/` | Database read/write helpers keeping SQL out of business logic |
| `services/providers/` | Isolated HTTP clients for PyPI, OSV.dev, and GitHub (plus payload extraction) |
| `services/` | Scan orchestration, normalization, and heuristic health evaluation |

### Database (`PostgreSQL`)
Data persistence is intentionally split into:
- **Core records:** `dependencies`, `scan_runs`
- **Raw provider payloads (audit & reprocessing):** `raw_api_responses` (including failed requests and status codes)
- **Normalized domain tables (dashboard queries):** `package_metadata`, `vulnerabilities`, `repository_health`

Schema evolution is managed exclusively with **Alembic** migrations located in `database/migrations/`. Tables are not created automatically at app startup.

## Security Boundaries
- Optional `GITHUB_TOKEN` and `DATABASE_URL` live only in backend environment variables (`.env`, gitignored).
- No provider tokens or database credentials are ever returned to or bundled in the frontend.
- Untrusted package inputs are validated before constructing external URLs or database queries.

## Non-Goals (V1)
No Redis, Kafka, Celery, microservices, Kubernetes, multi-tenancy, authentication, or AI features.
