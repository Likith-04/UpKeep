# UPkeep Architecture

UPkeep uses a **modular monolith** architecture (React SPA + FastAPI + PostgreSQL 18) designed for single-developer maintainability, clear tenant isolation, and zero distributed job infrastructure.

---

## Implemented Architecture (as of M10.1)

- **Frontend (`frontend/`):** React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + `react-router-dom` v7 (`Login`, `Onboarding` with Create / Join / Waiting options, `Overview`, `Dependencies`, `Dependency Details`, `Security`, `Activity`, `Settings` with Admin team/member/join-code management). Typed `fetch` client (`services/api.ts`) with `credentials: 'include'`, in-memory `X-CSRF-Token`, separate normal (`8s`) and scan (`45s`) timeouts.
- **Backend (`backend/`):** FastAPI + Pydantic v2 + SQLAlchemy 2.x + Psycopg 3 + Alembic + Authlib (Google OIDC) + `httpx` + `packaging`. Structured JSON stdout logging with `X-Request-ID` and secret redaction.
- **Databases:**
  - Native **PostgreSQL 18.4** (`upkeep_dev` / `upkeep_test`, isolated least-privilege roles).
  - Containerized **PostgreSQL 18** (`upkeep_compose`, volume `/var/lib/postgresql`, no host port `5432` collision).
- **External providers:** `PyPI`, `OSV.dev` (bounded `next_page_token` pagination up to 5 pages), and SSRF-safe `GitHub` (`api.github.com` fixed host).
- **Automation & reliability:** Reusable `scheduler_service`, protected `POST /api/internal/scans/run` (`X-Scheduler-Secret`), local CLI (`python -m app.cli_scan`), atomic `recover_stale_scans()`.

```mermaid
flowchart LR
    U["User (Browser)"] --> NG["Nginx (Compose :8080)\nSPA + /api/ proxy"]
    NG --> BE["FastAPI Backend\nAuth/OIDC + RBAC + Providers\nScheduler + Logging"]
    BE --> DB[("PostgreSQL 18\n15 tables (rev 0005)")]
    BE --> PYPI["PyPI JSON API"]
    BE --> OSV["OSV.dev API"]
    BE --> GH["GitHub REST API"]
```

---

## Relational Data Model (Revision `0005_org_join_codes` — 15 App Tables)

Managed exclusively via forward-only **Alembic** migrations in `database/migrations/`.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : "authenticates (CASCADE)"
    USERS ||--o{ ORGANIZATION_MEMBERSHIPS : "belongs (RESTRICT)"
    USERS ||--o{ JOIN_CODE_ATTEMPTS : "rate-limit (CASCADE)"
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERSHIPS : "has (RESTRICT)"
    ORGANIZATIONS ||--o{ TEAMS : "owns (RESTRICT)"
    TEAMS ||--o{ TEAM_MEMBERSHIPS : "composite FK (RESTRICT)"
    ORGANIZATION_MEMBERSHIPS ||--o{ TEAM_MEMBERSHIPS : "composite FK (RESTRICT)"
    TEAMS ||--o{ ORGANIZATION_JOIN_CODES : "composite FK (RESTRICT)"
    USERS ||--o{ ORGANIZATION_JOIN_CODES : "created_by (RESTRICT)"
    TEAMS ||--o{ DEPENDENCIES : "composite FK (RESTRICT)"
    DEPENDENCIES ||--o{ SCAN_RUNS : "tracks (RESTRICT)"
    SCAN_RUNS ||--o{ RAW_API_RESPONSES : "raw JSONB (RESTRICT)"
    SCAN_RUNS ||--o| PACKAGE_METADATA : "UNIQUE (RESTRICT)"
    SCAN_RUNS ||--o{ VULNERABILITIES : "UNIQUE scan+adv (RESTRICT)"
    SCAN_RUNS ||--o| REPOSITORY_HEALTH : "UNIQUE (RESTRICT)"
```

### Key Identity & Membership Rules
- **Unassigned users:** A `users` row keyed by `UNIQUE(auth_provider, external_subject)` (Google `sub`) may exist with **zero** `organization_memberships`.
- **Membership-scoped roles:** No global roles exist. Effective permissions are recalculated from PostgreSQL on every request for the session's active `(organization_id, team_id)`.
- **Join codes:** `organization_join_codes` stores only SHA-256 `code_hash` (`UNIQUE`), composite FK `(organization_id, team_id)`, `expires_at > created_at`, `0 <= redemption_count <= max_redemptions <= 1000`, and locks rows with `SELECT ... FOR UPDATE` during redemption. `join_code_attempts` tracks failed attempts per user without storing submitted plaintext codes.
- **Historical protection:** `ON DELETE RESTRICT` preserves organizations, teams, dependencies, scan runs, and provider records when memberships change or are removed.
- **Workspace switching:** `POST /api/orgs/active` independently verifies membership; frontend increments `workspaceVersion` to remount route components and clear stale state.

---

## Production Architecture (Google Cloud — Prepared in M11, Not Yet Provisioned)

Single-origin HTTPS deployment per `DEC-047` and `DEC-050` (eliminates Firebase Hosting cookie stripping from `DEC-046`):

- **Single-Origin Cloud Run (`Dockerfile`):** 3-stage build (`node:22-alpine` builds SPA with `VITE_API_BASE_URL=""` → `python:3.12-slim` runtime-only venv → non-root `uid=999(upkeep)` serving FastAPI + `STATIC_DIR=/workspace/frontend/dist`, `PORT=8080`, `--no-access-log`, `linux/amd64`).
- **Routing & Security Headers:** FastAPI serves `/` and React Router deep links via `index.html`, caches `/assets/*` as `public, max-age=31536000, immutable`, strictly preserves JSON `404` for `/api` and `/api/*`, blocks path traversal via `is_relative_to(static_root)`, and adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store` on `/api/*`.
- **Database:** Cloud SQL for PostgreSQL 18 Enterprise (`db-f1-micro` single-zone, 10 GB SSD, no HA/replicas) via Unix socket connector (`--set-cloudsql-instances`), conservative pooling (`DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`, `max-instances=3` → peak `15` connections).
- **Jobs, Secrets & CI/CD:** Dedicated Cloud Run Jobs (`alembic upgrade head`, `cli_demo provision --production`), Artifact Registry, Secret Manager (separate web-service vs provisioning-job secrets), Cloud Scheduler (`X-Scheduler-Secret`), Cloud Logging/Monitoring, and GitHub Actions WIF (`.github/workflows/deploy.yml`).
