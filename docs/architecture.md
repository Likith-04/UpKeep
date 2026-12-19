# UPkeep V1 Architecture

UPkeep V1 uses a straightforward **two-tier architecture** designed to stay maintainable, testable, and easy to explain without distributed infrastructure.

---

## Implemented Architecture (as of M2 Final Completion)

- **Frontend (`frontend/`):** React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + `react-router-dom` v7 (`Overview`, `Dependencies`, `Dependency Details`, `Security`, `Activity`, `Settings`). Uses a typed `fetch` client (`services/api.ts`) with separate normal (`8s`) and scan (`45s`) timeouts, `useApiResource` hook (`AbortController`), accessible icon+label `StatusBadge` components, and `safeExternalUrl` link validation.
- **Backend (`backend/`):** FastAPI + Pydantic v2 + `pydantic-settings` + SQLAlchemy 2.x + Psycopg 3 + Alembic + `packaging`.
- **Database (Local Dev & Test):** Native **PostgreSQL 18.4** with two isolated databases (`upkeep_dev`, `upkeep_test`) and dedicated least-privilege roles (`upkeep_dev_user`, `upkeep_test_user`). `PUBLIC` access is revoked on both databases.
- **External providers (`PyPI`, `OSV.dev`, `GitHub`):** **Implemented in `backend/app/services/providers/`** using bounded synchronous `httpx.Client` (`follow_redirects=False`, streaming size cap, safe retries, fixed hosts, token redaction).
- **Scan orchestration & health evaluation:** **Implemented in `backend/app/services/{scan_service.py,health_evaluator.py}`** using two short DB transactions around the HTTP phase and a PostgreSQL partial unique index (`uq_scan_runs_one_active_per_dependency`) preventing overlapping scans.
- **Auth & RBAC:** Not implemented in V1. Temporary dev dependency/scan endpoints resolve a configured dev/test workspace and **fail closed (`403`)** outside `development`/`test` environments.

```mermaid
flowchart LR
    User["User (Browser / Client)"] --> FE["Frontend\nReact + TypeScript + Vite\nTailwind CSS v4"]
    FE -->|"GET /api/health"| BE["FastAPI Backend\nRoutes -> Services -> Repositories\nSQLAlchemy 2.x + Psycopg 3"]
    BE -->|"DATABASE_URL\n(upkeep_dev_user)"| DEVDB[("Local PostgreSQL 18\nupkeep_dev")]
    TESTS["pytest -m integration / api\n+ Alembic (-x target=test)"] -->|"TEST_DATABASE_URL\n(upkeep_test_user + strict guard)"| TESTDB[("Local PostgreSQL 18\nupkeep_test")]
```

---

## Database Schema (8 Tables — Revision `0003_scan_lock_and_archived`)

Managed exclusively via incremental **Alembic** migrations in `database/migrations/` (targeted by `backend/alembic.ini`). No `Base.metadata.create_all()` runs on startup. Uses standard PostgreSQL 18 features only — **zero extensions**.

**All 7 foreign keys enforce `ON DELETE RESTRICT`** (historical security records are never silently cascaded away). Provider record ownership derives strictly through:
`provider record → scan_run → dependency → team → organization`.

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ TEAMS : "owns (RESTRICT)"
    TEAMS ||--o{ DEPENDENCIES : "owns via composite FK (RESTRICT)"
    DEPENDENCIES ||--o{ SCAN_RUNS : "tracks (RESTRICT)"
    SCAN_RUNS ||--o{ RAW_API_RESPONSES : "logs (NOT NULL, RESTRICT)"
    SCAN_RUNS ||--o| PACKAGE_METADATA : "snapshot (UNIQUE, RESTRICT)"
    SCAN_RUNS ||--o{ VULNERABILITIES : "advisories (UNIQUE scan+advisory, RESTRICT)"
    SCAN_RUNS ||--o| REPOSITORY_HEALTH : "snapshot (UNIQUE, RESTRICT)"
```

| Table | Purpose | Key Integrity Rules & Indexes |
| --- | --- | --- |
| `organizations` | Top-level tenant boundary | `UNIQUE(slug)`, non-blank `name`/`slug` CHECKs |
| `teams` | Team scoped to an organization | `FK organization_id -> organizations.id (RESTRICT)`, `UNIQUE(organization_id, slug)`, `UNIQUE(organization_id, id)` |
| `dependencies` | Registered package + canonical identity | Composite `FK (organization_id, team_id) -> teams(organization_id, id) (RESTRICT)`, `UNIQUE(team_id, ecosystem, normalized_package_name, canonical_version)`, indexed `organization_id`, `team_id`, `normalized_package_name` |
| `scan_runs` | Scan execution history | `FK dependency_id -> dependencies.id (RESTRICT)`, `status` CHECK, `completed_at IS NULL OR completed_at >= started_at`, index `(dependency_id, started_at DESC)`, **partial unique index `uq_scan_runs_one_active_per_dependency`** (`WHERE status IN ('pending','running')`) |
| `raw_api_responses` | Raw provider payloads & failures | `scan_run_id NOT NULL FK (RESTRICT)`, `provider` CHECK, `status_code` `100..599` CHECK, `JSONB(none_as_null=True)` + `jsonb_typeof` CHECK (`DEC-019`), index `(scan_run_id, provider)` |
| `package_metadata` | Normalized PyPI snapshot | `scan_run_id NOT NULL FK (RESTRICT)`, `UNIQUE(scan_run_id)` |
| `vulnerabilities` | Normalized OSV advisories | `scan_run_id NOT NULL FK (RESTRICT)`, `UNIQUE(scan_run_id, advisory_id)`, non-blank `advisory_id`, nullable `severity`, `JSONB` `affected_ranges` & `references` |
| `repository_health` | Normalized GitHub snapshot | `scan_run_id NOT NULL FK (RESTRICT)`, `UNIQUE(scan_run_id)`, non-blank `repository_url`, non-negative `stars`/`forks`/`open_issues`, nullable `archived` boolean (`0003`) |

### Why `organization_id` Is Stored Directly on `dependencies` (`DEC-022`)
- **Benefit:** Fast org-wide inventory/dashboard queries without joining `teams`.
- **Integrity:** Composite FK `(organization_id, team_id) -> teams(organization_id, id)` makes cross-organization team links impossible at the database level.
- **Trade-off:** One extra indexed UUID column per dependency row.
- **Important limitation:** Relational ownership constraints do **not** provide authenticated tenant isolation; authentication, memberships, and RBAC are out of scope for V1.

---

## Backend Module Responsibilities

| Module | Responsibility |
| --- | --- |
| `api/routes/` | Thin FastAPI handlers (`health.py`: liveness & readiness; `dependencies.py`: register/list/retrieve) |
| `schemas/` | Pydantic validation & response DTOs (`health.py`, `dependency.py` with `extra="forbid"`) |
| `services/` | Business logic & identity normalization (`dependency_service.py`: PEP 508 + PEP 440 + dev workspace guard) |
| `repositories/` | Tenant-scoped SQLAlchemy queries & persistence (`dependency_repository.py`) |
| `models/` | 8 SQLAlchemy 2.x ORM models |
| `database/` | `Base` naming convention (`base.py`), lazy pooled engine, readiness probe, strict test DB guard (`session.py`) |
| `core/` | Centralized `pydantic-settings` config (`config.py`; DB URLs masked with `repr=False`) |
| `services/providers/` | Isolated PyPI, OSV.dev, and GitHub HTTP clients (`base.py`, `pypi_provider.py`, `osv_provider.py`, `github_provider.py`) |
| `services/` | `dependency_service.py`, `health_evaluator.py`, `scan_service.py` (two-phase TX orchestration) |

---

## Planned Production Architecture (Google Cloud — Not Yet Provisioned)

```mermaid
flowchart LR
    U["User (Browser)"] --> FH["Firebase Hosting\n(React SPA)"]
    FH -->|"HTTPS REST"| CR["Google Cloud Run\n(Dockerized FastAPI)"]
    CR -->|"Secret Manager"| SM["Google Secret Manager\n(DATABASE_URL, GITHUB_TOKEN)"]
    CR -->|"Supported Cloud SQL\nconnection mechanism"| CSQL[("Google Cloud SQL\nPostgreSQL 18")]
    AR["Artifact Registry\n(Container Images)"] -.-> CR
    GHA["GitHub Actions CI/CD\n(PG Service Container + Alembic)"] -.-> CR
    CR --> OBS["Cloud Logging &\nCloud Monitoring"]
    SCH["Cloud Scheduler\n(Future Scheduled Scans)"] -.-> CR
```

- **Connection pooling:** Worst-case DB connections ≈ `max_cloud_run_instances × (DB_POOL_SIZE + DB_MAX_OVERFLOW)` + migration overhead.
- **Migrations:** Run `alembic upgrade head` once as a controlled CI/CD deployment job before traffic shift — never inside app replicas.
- **Probes:** `GET /api/health` (liveness) and `GET /api/health/ready` (DB readiness) map directly to Cloud Run startup/readiness probes.

---

## Non-Goals (V1)
No Redis, Kafka, Celery, Kubernetes, microservices, authentication/RBAC UI, dependency deletion/scanning endpoints (yet in M2), Supabase SDKs, local Docker Compose, or AI features.
