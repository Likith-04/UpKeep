# UPkeep — Open-Source Dependency & Security Hub

[![CI](https://github.com/Likith-04/UpKeep/actions/workflows/ci.yml/badge.svg)](https://github.com/Likith-04/UpKeep/actions/workflows/ci.yml)

**UPkeep** is a multi-tenant open-source dependency monitoring and security intelligence platform built for the **Progress Software AI Engineering Intern Assignment 2026** by **Likith Raj H**.

- **Problem:** Engineering teams routinely ship outdated or vulnerable open-source packages because metadata, vulnerability advisories, and upstream repository maintenance live in separate systems with inconsistent failure signals.
- **What UPkeep solves:** It consolidates package intelligence from **PyPI**, **OSV.dev**, and **GitHub** into a single team-scoped dashboard, separates raw provider snapshots from normalized relational records, tracks scan history without silently hiding failed lookups as "clean", and enforces organization/team role-based access control.
- **Target users:** Software engineering teams, tech leads, and security-conscious developers managing Python dependencies across multiple teams.
- **Live application:** [https://upkeep-408516373258.asia-south1.run.app](https://upkeep-408516373258.asia-south1.run.app)
- **Repository:** `Likith-04/UpKeep` | **GCP project:** `causal-block-518214-t8` (`asia-south1`)
- **Stack:** React 19, TypeScript 5.8, Vite 6, Tailwind CSS v4, React Router v7 · Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Psycopg 3, Alembic, Authlib, `argon2-cffi`, `httpx`, `packaging` · PostgreSQL 18 · Google Cloud Run, Cloud SQL, Secret Manager, Artifact Registry, Cloud Scheduler, Cloud Logging, Cloud Monitoring · GitHub Actions (WIF)

---

## Table of Contents

1. [Assessor Access](#1-assessor-access)
2. [Implemented Features](#2-implemented-features)
3. [Architecture Diagrams](#3-architecture-diagrams)
4. [Engineering Architecture & Decisions](#4-engineering-architecture--decisions)
5. [Data Providers](#5-data-providers)
6. [Database Design & SQL Example](#6-database-design--sql-example)
7. [Authentication & Authorization](#7-authentication--authorization)
8. [Failure Handling](#8-failure-handling)
9. [Local Development](#9-local-development)
10. [Testing & Evaluation](#10-testing--evaluation)
11. [Production Cloud Deployment](#11-production-cloud-deployment)
12. [CI/CD Pipeline](#12-cicd-pipeline)
13. [Scalability & Monthly Cost](#13-scalability--monthly-cost)
14. [Security, Safety & Limitations](#14-security-safety--limitations)
15. [Monitoring & Maintenance](#15-monitoring--maintenance)
16. [Assignment Deliverables Matrix](#16-assignment-deliverables-matrix)
17. [Demo Video](#17-demo-video)

---

## 1. Assessor Access

Open the live application at **[https://upkeep-408516373258.asia-south1.run.app](https://upkeep-408516373258.asia-south1.run.app)**.

Two sign-in methods are available:
- **Demo Access (recommended for evaluation):** Sign in with any of the seven pre-provisioned assessor accounts below. **Production passwords are supplied privately with the assignment submission** and are never stored in this repository, migrations, images, or logs.
- **Google OAuth:** Click **Continue with Google** to register a personal Google identity. New Google users land on the onboarding screen where they can create a separate organization, redeem a team join code, or wait for an Admin to add them by email. Google users cannot access the demo sandbox, and demo users cannot access real organizations.

### Provisioned Demo Accounts (`UPkeep Demo Engineering` — Isolated Sandbox)

All seven accounts are verified active in production (`DEMO_LOGIN_ENABLED=true`) with expiry **`2027-01-19T09:43:38Z`** (covering the assessment window).

| Email | Role | Team Assignment | Access Scope |
| --- | --- | --- | --- |
| `admin@upkeep.demo` | **Admin** | Backend Engineering, AI Engineering | Full management within `UPkeep Demo Engineering`: both teams, member management, join codes, org scan interval, dependency registration, and scans |
| `manager@upkeep.demo` | **Manager** | Backend Engineering | View, register dependencies, and trigger scans in `Backend Engineering` only (blocked from `AI Engineering` and Admin controls) |
| `member1@upkeep.demo` | **Member** | Backend Engineering | Read-only access to `Backend Engineering` dependencies, security findings, and scan activity |
| `member2@upkeep.demo` | **Member** | Backend Engineering | Read-only access to `Backend Engineering` |
| `member3@upkeep.demo` | **Member** | Backend Engineering | Read-only access to `Backend Engineering` |
| `member4@upkeep.demo` | **Member** | AI Engineering | Read-only access to `AI Engineering` (blocked from `Backend Engineering`) |
| `member5@upkeep.demo` | **Member** | AI Engineering | Read-only access to `AI Engineering` |

**Pre-scanned demo dependencies** (real PyPI, OSV.dev, and GitHub data — zero fabricated results):
- **Backend Engineering:** `requests 2.19.0`, `fastapi 0.115.0`, `httpx 0.28.1`
- **AI Engineering:** `numpy 1.24.0`, `pandas 2.0.0`, `pillow 9.0.0` (88 real advisories surfaced across AI Engineering)

> **Multi-account tip:** Browser tabs share the same `HttpOnly` session cookie. To test Admin, Manager, and Member simultaneously, use separate browser profiles or incognito windows.

---

## 2. Implemented Features

- **Dependency registration & identity normalization:** Register Python (`PyPI`) packages with PEP 508 canonical package names (`My_Package`, `my.package` -> `my-package`) and PEP 440 canonical version identities (`1.0.0` -> `1`), preserving originally submitted strings and preventing team-level duplicates.
- **Three-provider dependency intelligence:** Independent integrations for PyPI JSON API (metadata + upstream repo discovery), OSV.dev API (bounded pagination up to 5 pages, unknown severity preserved as `NULL`), and SSRF-safe GitHub REST API (stars, forks, open issues, last push, archived status).
- **Explainable health assessment:** Three separate dimensions — *Security*, *Version Freshness* (PEP 440 comparison), and *Repository Maintenance* — combined into an explainable summary (`healthy`, `monitor`, `needs_attention`, `incomplete_assessment`) that never treats missing data as safe.
- **Raw & normalized persistence:** Every provider attempt is stored as immutable-by-convention scan history in `raw_api_responses` (`JSONB`) separately from normalized `package_metadata`, `vulnerabilities`, and `repository_health` tables.
- **Manual & automated scanning:** Trigger scans from the UI/API with a PostgreSQL partial unique lock preventing concurrent duplicate scans, plus a protected daily scheduler endpoint (`POST /api/internal/scans/run`), local CLI runner (`python -m app.cli_scan`), and atomic stale-scan recovery.
- **Multi-view dashboard (React Router):** Login, Onboarding (Create / Join / Waiting), Overview (server-aggregated metrics + recent scans), Dependencies (search, filters, pagination, registration modal), Dependency Details (health dimensions, vulnerability list with severity filter, scan history), Security (workspace-wide findings including `UNKNOWN` severity), Activity (scan runs + per-provider statuses), and Settings (Admin team/member/join-code management & scan interval).
- **Organizations, teams & RBAC:** Multi-tenant isolation with organization-scoped **Admin**, team-assigned **Manager**, and read-only **Member** roles, enforced on the backend for every endpoint.
- **Team join codes:** Admin-generated, single-team, Member-only invite codes (`UPK-...`, 128-bit CSPRNG, SHA-256 hash-only storage, expiry, max-redemption cap, `SELECT ... FOR UPDATE` row locking, DB-backed rate limiting).
- **Authentication:** Google OAuth 2.0 / OIDC (`authlib`) as primary identity, plus restricted Demo Access (`argon2-cffi` Argon2id hashing, advisory-locked DB rate limiting, expiry/disable enforcement, and strict `organizations.is_demo` sandbox isolation).
- **Failure handling & observability:** Independent per-provider failure isolation (`completed` / `partial` / `failed`), structured JSON stdout logs with `X-Request-ID` and secret redaction, `--no-access-log` to protect OAuth query strings, `/api/health` + `/api/health/ready`, and Cloud Monitoring uptime checks.

---

## 3. Architecture Diagrams

### A. Complete System Architecture

```mermaid
flowchart LR
    User["Users & Assessors (HTTPS)"]

    subgraph GCP["Google Cloud Platform (asia-south1 / causal-block-518214-t8)"]
        subgraph Run["Cloud Run Service: upkeep (Single HTTPS Origin)"]
            SPA["React 19 + TypeScript SPA (STATIC_DIR)"]
            API["FastAPI Backend (Non-root, Port 8080)"]
            Auth["Auth & RBAC (Google OIDC, Demo Argon2id, Sessions, CSRF)"]
            Engine["Dependency Intelligence Engine (Providers, Normalizer, Health Evaluator)"]
            SPA -->|"Same-origin /api/*"| API
            API --> Auth
            API --> Engine
        end

        SQL[("Cloud SQL PostgreSQL 18\nupkeep-pg18 (db-f1-micro, 10 GB SSD)\nRaw JSONB + Normalized + Auth Tables")]
        Sched["Cloud Scheduler\nDaily 03:00 IST"]
        Secrets["Secret Manager\n(13 Secrets, Per-SA IAM)"]
        Jobs["Cloud Run Jobs\nupkeep-migrate / upkeep-demo-provision"]
        AR["Artifact Registry\nupkeep (linux/amd64)"]
        Obs["Cloud Logging & Monitoring\n(JSON Logs + Uptime Check)"]
    end

    subgraph Providers["External Data Providers"]
        PyPI["PyPI JSON API"]
        OSV["OSV.dev API"]
        GH["GitHub REST API"]
    end

    GHA["GitHub Actions\nCI + WIF Deploy (Guarded)"]

    User --> SPA
    Auth --> SQL
    Engine --> SQL
    Engine --> PyPI
    Engine --> OSV
    Engine --> GH
    Sched -->|"POST /api/internal/scans/run\nX-Scheduler-Secret"| API
    Secrets -.->|"Mounted secrets"| Run
    Secrets -.->|"Migration & demo secrets"| Jobs
    Jobs --> SQL
    Run --> Obs
    GHA -->|"OIDC WIF (no JSON key)"| AR
    AR --> Run
    AR --> Jobs
```

### B. Data Collection & Processing Workflow

```mermaid
flowchart TD
    Start["Register Dependency\n(PEP 508 name + PEP 440 version)"] --> Trigger{"Scan Trigger"}
    Trigger -->|"Manual (Admin/Manager)"| Lock["Create scan_run (running)\nPartial unique active-scan lock"]
    Trigger -->|"Cloud Scheduler / CLI"| Stale["Recover stale running scans\n(>10m -> failed)"] --> Lock

    Lock --> PyPI["1. Fetch PyPI JSON\n(GET /pypi/{pkg}/json)"]
    Lock --> OSV["2. Fetch OSV.dev\n(POST /v1/query, <=5 pages)"]
    PyPI -->|"Extract trusted GitHub URL"| GH["3. Fetch GitHub Repo\n(GET api.github.com/repos/{o}/{r})"]

    PyPI --> Raw["Persist Raw Responses\n(raw_api_responses JSONB)"]
    OSV --> Raw
    GH --> Raw

    Raw --> Norm["Normalize Available Data\n(package_metadata, vulnerabilities,\nrepository_health; unknowns = NULL)"]
    Norm --> Health["Evaluate Health Dimensions\n(Security, Freshness, Maintenance)"]
    Health --> Status{"Provider Outcomes"}
    Status -->|"All applicable ok"| Completed["scan_runs.status = completed"]
    Status -->|"Some failed / PyPI 404"| Partial["scan_runs.status = partial\n(Preserve successful data;\nfailed OSV != 0 vulns)"]
    Status -->|"All failed"| Failed["scan_runs.status = failed"]

    Completed --> UI["Dashboard Views\n(Overview, Dependencies, Details,\nSecurity, Activity)"]
    Partial --> UI
    Failed --> UI
```

### C. Organization & Team Access Architecture

```mermaid
flowchart TD
    User["Authenticated User\n(Google sub OR Demo account)"] --> Sandbox{"organizations.is_demo"}
    Sandbox -->|"auth_provider = demo"| DemoOrg["UPkeep Demo Engineering\n(is_demo = true)"]
    Sandbox -->|"auth_provider = google"| RealOrg["User Organizations\n(is_demo = false)"]

    DemoOrg --> Admin["Admin\n(Both teams + members\n+ join codes + settings)"]
    DemoOrg --> Mgr["Manager\n(Assigned team only:\nregister + scan)"]
    DemoOrg --> Mem["Member\n(Assigned team only:\nread-only)"]

    RealOrg --> Onboard{"Has Membership?"}
    Onboard -->|"0 orgs"| Opts["/onboarding:\nCreate Org | Join Code | Wait"]
    Onboard -->|"Member/Manager/Admin"| RBAC["Backend verifies org + team\nrole on every request"]
```

### D. Database Entity Relationship Diagram (Revision `0006_demo_auth_sandbox` — 17 App Tables)

Derived directly from `backend/app/models/*.py` and `database/migrations/versions/0001`–`0006` (plus Alembic's `alembic_version` metadata table).

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ TEAMS : "owns (RESTRICT)"
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERSHIPS : "has (RESTRICT)"
    ORGANIZATIONS ||--o{ DEPENDENCIES : "composite FK (RESTRICT)"
    TEAMS ||--o{ DEPENDENCIES : "composite FK (RESTRICT)"
    TEAMS ||--o{ TEAM_MEMBERSHIPS : "composite FK (RESTRICT)"
    ORGANIZATION_MEMBERSHIPS ||--o{ TEAM_MEMBERSHIPS : "composite FK (RESTRICT)"
    TEAMS ||--o{ ORGANIZATION_JOIN_CODES : "composite FK (RESTRICT)"

    USERS ||--o{ ORGANIZATION_MEMBERSHIPS : "belongs (RESTRICT)"
    USERS ||--o{ ORGANIZATION_JOIN_CODES : "created_by (RESTRICT)"
    USERS ||--o{ SESSIONS : "holds (CASCADE)"
    USERS ||--o{ JOIN_CODE_ATTEMPTS : "rate limit (CASCADE)"
    USERS ||--o| DEMO_CREDENTIALS : "demo only (CASCADE)"

    DEPENDENCIES ||--o{ SCAN_RUNS : "tracks (RESTRICT)"
    SCAN_RUNS ||--o{ RAW_API_RESPONSES : "raw JSONB (RESTRICT)"
    SCAN_RUNS ||--o| PACKAGE_METADATA : "UNIQUE scan_run_id (RESTRICT)"
    SCAN_RUNS ||--o{ VULNERABILITIES : "UNIQUE scan+adv (RESTRICT)"
    SCAN_RUNS ||--o| REPOSITORY_HEALTH : "UNIQUE scan_run_id (RESTRICT)"

    ORGANIZATIONS {
        uuid id PK
        string slug UK
        string name
        int scan_interval_hours
        bool is_demo
    }
    TEAMS {
        uuid id PK
        uuid organization_id FK
        string slug
        string name
    }
    USERS {
        uuid id PK
        string auth_provider
        string external_subject
        string email
        bool email_verified
        string display_name
    }
    DEPENDENCIES {
        uuid id PK
        uuid organization_id FK
        uuid team_id FK
        string ecosystem
        string package_name
        string normalized_package_name
        string installed_version
        string canonical_version
    }
    SCAN_RUNS {
        uuid id PK
        uuid dependency_id FK
        string status
        timestamptz started_at
        timestamptz completed_at
        text error_summary
    }
    RAW_API_RESPONSES {
        uuid id PK
        uuid scan_run_id FK
        string provider
        bool success
        int http_status_code
        jsonb response_json
        text error_message
        timestamptz fetched_at
    }
    PACKAGE_METADATA {
        uuid id PK
        uuid scan_run_id FK "UNIQUE"
        string latest_version
        text description
        text source_repository_url
        timestamptz latest_release_date
    }
    VULNERABILITIES {
        uuid id PK
        uuid scan_run_id FK
        string advisory_id
        text summary
        string severity
        jsonb affected_ranges
        jsonb references
    }
    REPOSITORY_HEALTH {
        uuid id PK
        uuid scan_run_id FK "UNIQUE"
        text repository_url
        int stars
        int forks
        int open_issues
        timestamptz last_pushed_at
        bool archived
    }
    ORGANIZATION_MEMBERSHIPS {
        uuid id PK
        uuid organization_id FK
        uuid user_id FK
        string role
    }
    TEAM_MEMBERSHIPS {
        uuid id PK
        uuid organization_id FK
        uuid team_id FK
        uuid user_id FK
    }
    SESSIONS {
        uuid id PK
        uuid user_id FK
        string token_hash UK
        string csrf_token
        uuid active_organization_id FK
        uuid active_team_id FK
        timestamptz expires_at
        timestamptz revoked_at
    }
    ORGANIZATION_JOIN_CODES {
        uuid id PK
        uuid organization_id FK
        uuid team_id FK
        string code_hash UK
        int max_redemptions
        int redemption_count
        timestamptz expires_at
        timestamptz revoked_at
        uuid created_by_user_id FK
    }
    JOIN_CODE_ATTEMPTS {
        uuid id PK
        uuid user_id FK
        bool succeeded
        timestamptz attempted_at
    }
    DEMO_CREDENTIALS {
        uuid user_id PK,FK
        text password_hash
        bool is_active
        timestamptz expires_at
    }
    DEMO_LOGIN_ATTEMPTS {
        uuid id PK
        string email_hash
        string source_key
        timestamptz attempted_at
    }
    OAUTH_STATES {
        uuid id PK
        string state_hash UK
        string nonce
        string redirect_path
        timestamptz expires_at
        timestamptz consumed_at
    }
```

---

## 4. Engineering Architecture & Decisions

| Choice | Why Selected | Trade-off / Link |
| --- | --- | --- |
| **Modular monolith** (React SPA + FastAPI + PostgreSQL) | Single-developer maintainability, zero Redis/Celery/Kafka/Kubernetes overhead, clean separation between routes, services, repositories, and providers. | Horizontal scaling happens at the Cloud Run container level rather than per microservice ([UPkeep_DECISION_LOG.md](UPkeep_DECISION_LOG.md)). |
| **Single Cloud Run HTTPS origin** | Serving compiled Vite assets (`STATIC_DIR`) directly from FastAPI avoids Firebase Hosting's `__session` cookie-stripping restriction and eliminates cross-origin CORS complexity. | Trades edge CDN caching for simpler auth/cookie security (`DEC-046`, `DEC-047`, `DEC-050`). |
| **PostgreSQL 18 (native dev + Cloud SQL prod)** | Strong relational/composite FK constraints, `JSONB`, partial unique indexes, `SELECT ... FOR UPDATE` row locks, `pg_advisory_xact_lock`, and standard SQL portability. | Managed `db-f1-micro` accounts for most monthly spend (`DEC-017`, `DEC-051`). |
| **Separate raw & normalized tables** | Preserves provider audit trail, enables re-normalization without re-fetching, and distinguishes successful clean responses from failed lookups. | Higher storage usage than storing only latest state (`DEC-019`, `DEC-022`). |
| **Unknown != Healthy** | Failed OSV lookups, nonexistent PyPI packages (`404` + empty OSV `{}`), and missing GitHub repos remain `unknown` / `NULL` instead of `0` vulnerabilities or "healthy". | More nuanced UI badges, fewer silent false negatives (`DEC-035`). |
| **Two-phase DB + HTTP + concurrency locks** | Releases DB transactions before slow external HTTP calls; partial unique index `uq_scan_runs_one_active_per_dependency` prevents overlapping scans for the same dependency. | Overlapping manual/scheduled requests return `409 Conflict` cleanly (`DEC-030`, `DEC-031`). |

---

## 5. Data Providers

Shared HTTP client (`backend/app/services/providers/base.py`): `httpx.Client` with `follow_redirects=False`, timeout **`10.0s`** (`HTTP_TIMEOUT_SECONDS`), **`2` retries** (`HTTP_MAX_RETRIES`) with `0.5s` backoff on transient statuses (`429`, `502`, `503`, `504`), **`5 MiB`** streamed response size cap (`HTTP_MAX_RESPONSE_BYTES`), and bearer-token redaction in error messages.

| Provider | Endpoint | Purpose | Stored Fields | Pagination & Limits | Failure Behavior |
| --- | --- | --- | --- | --- | --- |
| **PyPI JSON API** | `GET https://pypi.org/pypi/{pkg}/json` | Authoritative Python package existence, latest version, release date, and upstream repo URL discovery | `raw_api_responses` + `package_metadata` (`latest_version`, `description`, `source_repository_url`, `latest_release_date`) | Single JSON response; `5 MiB` cap; no key required | `404` classified as `not_found`; prevents empty OSV `{}` from falsely marking nonexistent packages clean |
| **OSV.dev API** | `POST https://api.osv.dev/v1/query` | Known advisories affecting the exact installed version (`ecosystem: "PyPI"`) | `raw_api_responses` + `vulnerabilities` (`advisory_id`, `summary`, `severity` or `NULL`, `affected_ranges`, `references`) | Bounded `next_page_token` loop (`MAX_OSV_PAGES = 5`); fails closed if exceeded | Timeout / `5xx` / overflow never recorded as `0` vulnerabilities (`security = unknown`) |
| **GitHub REST API** | `GET https://api.github.com/repos/{owner}/{repo}` | Upstream repository maintenance activity and archived state | `raw_api_responses` + `repository_health` (`repository_url`, `stars`, `forks`, `open_issues`, `last_pushed_at`, `archived`) | Fixed host `api.github.com` only (SSRF-safe); `60 req/hr` unauthenticated or `5,000 req/hr` with optional `GITHUB_TOKEN` | Missing/non-GitHub URL -> `not_applicable` (`unknown`); `403` with `x-ratelimit-remaining: 0` -> `rate_limited` |

---

## 6. Database Design & SQL Example

Managed via **forward-only Alembic migrations** in `database/migrations/versions/`:

| Revision | Summary |
| --- | --- |
| `0001_initial_schema` | Initial 8-table schema (`organizations`, `teams`, `dependencies`, `scan_runs`, `raw_api_responses`, `package_metadata`, `vulnerabilities`, `repository_health`) |
| `0002_dep_identity_history` | Canonical PEP 508/PEP 440 identity columns, `ON DELETE RESTRICT` across historical tables, scan-scoped uniqueness & CHECK constraints |
| `0003_scan_lock_and_archived` | `repository_health.archived` column + partial unique index `uq_scan_runs_one_active_per_dependency` (`status IN ('pending','running')`) |
| `0004_auth_rbac_and_settings` | `users`, `organization_memberships`, `team_memberships`, `sessions`, `oauth_states`, `organizations.scan_interval_hours` |
| `0005_org_join_codes` | `organization_join_codes` (hash-only) and `join_code_attempts` |
| `0006_demo_auth_sandbox` | `organizations.is_demo`, `demo_credentials` (Argon2id), `demo_login_attempts`, `auth_provider` check constraint |

### Key Constraints & Indexes
- **Composite ownership FKs:** `(organization_id, team_id)` on `dependencies`, `team_memberships`, and `organization_join_codes` reference `teams(organization_id, id)` so cross-organization team references are impossible at the DB level.
- **Historical protection:** `ON DELETE RESTRICT` preserves organizations, teams, dependencies, scan runs, raw responses, and normalized records when memberships change.
- **Uniqueness:** `uq_users_provider_subject`, `uq_package_metadata_scan_run_id`, `uq_repository_health_scan_run_id`, `uq_vulnerabilities_scan_advisory`, `uq_sessions_token_hash`, `uq_oauth_states_state_hash`, `uq_org_join_codes_code_hash`, and canonical dependency uniqueness on `(team_id, ecosystem, normalized_package_name, canonical_version)`.
- **Performance & concurrency indexes:** `ix_scan_runs_dependency_started_at` (`dependency_id, started_at DESC`) for fast `LEFT JOIN LATERAL` latest-scan lookups; `uq_scan_runs_one_active_per_dependency` partial unique index; `ix_raw_api_responses_scan_run_provider`; `ix_demo_login_attempts_email_time` / `source_time`; `ix_join_code_attempts_user_time`.

### Example SQL Query (from [database/queries/dependency_summary.sql](database/queries/dependency_summary.sql))

Uses `LEFT JOIN LATERAL` to grab each dependency's latest scan while keeping never-scanned packages, pre-aggregates `vulnerabilities` in a CTE to prevent join fan-out double-counting, and uses `raw_api_responses.success` so failed OSV/PyPI calls evaluate to `NULL` (unknown) rather than `0`:

```sql
WITH vuln_counts AS (
    SELECT v.scan_run_id, COUNT(v.id)::INTEGER AS vuln_count
    FROM vulnerabilities AS v
    GROUP BY v.scan_run_id
)
SELECT
    d.package_name, d.installed_version, ls.status AS latest_scan_status,
    pm.latest_version, rh.stars AS github_stars,
    CASE
        WHEN ls.id IS NULL THEN NULL
        WHEN osv_raw.success IS DISTINCT FROM TRUE THEN NULL
        WHEN COALESCE(vc.vuln_count, 0) > 0 THEN vc.vuln_count
        WHEN pypi_raw.success IS DISTINCT FROM TRUE THEN NULL
        ELSE 0
    END AS known_vulnerability_count
FROM dependencies AS d
INNER JOIN teams AS t ON t.id = d.team_id AND t.organization_id = d.organization_id
INNER JOIN organizations AS o ON o.id = d.organization_id
LEFT JOIN LATERAL (
    SELECT sr.id, sr.status FROM scan_runs AS sr
    WHERE sr.dependency_id = d.id ORDER BY sr.started_at DESC, sr.id DESC LIMIT 1
) AS ls ON TRUE
LEFT JOIN package_metadata AS pm ON pm.scan_run_id = ls.id
LEFT JOIN repository_health AS rh ON rh.scan_run_id = ls.id
LEFT JOIN raw_api_responses AS pypi_raw ON pypi_raw.scan_run_id = ls.id AND pypi_raw.provider = 'pypi'
LEFT JOIN raw_api_responses AS osv_raw ON osv_raw.scan_run_id = ls.id AND osv_raw.provider = 'osv'
LEFT JOIN vuln_counts AS vc ON vc.scan_run_id = ls.id
WHERE o.slug = 'local-workspace' AND t.slug = 'default';
```

See also [database/seed.sql](database/seed.sql) (idempotent local-only synthetic dev seed — never run against production) and [backend/app/cli_demo.py](backend/app/cli_demo.py) (explicit idempotent demo sandbox provisioning).

---

## 7. Authentication & Authorization

- **Google OAuth 2.0 / OIDC (`authlib`):** Minimal scopes (`openid email profile`); verifies single-use SHA-256 `oauth_states`, OIDC `nonce`, JWKS signature, `iss`, `aud`, `exp`, non-blank `sub`, and `email_verified`. Stable key is `(auth_provider, external_subject)`.
- **Demo Access (`demo_credentials`):** Argon2id (`time_cost=2`, `memory_cost=65536` / 64 MiB, `parallelism=2`), dummy hash timing equalization, advisory-locked DB rate limiting (`8`/email, `20`/source IP per `15m`), live `DEMO_LOGIN_ENABLED` + expiry checks, and strict `organizations.is_demo` isolation. Production passwords are `>=12` chars and weak testing passwords are rejected.
- **Sessions & CSRF:** Opaque random cookie token (only SHA-256 `token_hash` stored in PostgreSQL); `HttpOnly`, `SameSite=Lax`, `Secure=True` outside `development`/`test`. Every mutating cookie-authenticated endpoint requires `X-CSRF-Token` matched with `hmac.compare_digest` (held in React memory, never `localStorage`). Pre-auth demo login rejects cross-origin `Origin` headers with `403`.
- **Join-code security:** 128-bit CSPRNG entropy (`UPK-...`), SHA-256 hash-only storage, single-use display upon creation, expiry & `max_redemptions`, `SELECT ... FOR UPDATE` row locking, DB rate limit (`10` failures / `15m` / user), Member-only privilege.

### Permission Matrix (Enforced on FastAPI Backend)

| Action | Unauthenticated | Member | Manager | Admin *(Org-Scoped)* |
| --- | :---: | :---: | :---: | :---: |
| Health / readiness probes | Allow | Allow | Allow | Allow |
| Create org / redeem Member join code / logout | `401` | Allow | Allow (`409` diff team) | Allow |
| View dependencies, security & activity | `401` | Active team | Active team | Any org team |
| Register dependency / trigger manual scan | `401` | `403` | Assigned team | Any org team |
| Create teams, manage members, join codes, org settings | `401` | `403` | `403` | Allow (non-Admin targets; last Admin protected) |
| Trigger scheduled scan batch (`POST /api/internal/scans/run`) | `X-Scheduler-Secret` (`403` / `503`) | — | — | — |

> **Design assumption — Organization-scoped Admin:** Admin privileges apply strictly within the organization(s) where the user holds an `admin` row in `organization_memberships`. UPkeep deliberately has **no** global/platform-wide super-admin role that bypasses tenant isolation.

Full details: [docs/security.md](docs/security.md).

---

## 8. Failure Handling

| Scenario | Actual Behavior | Verification |
| --- | --- | --- |
| **Nonexistent package** (e.g., `upkeep-nonexistent-pkg-999999 1.0.0`) | PyPI returns `404` (`not_found`), GitHub marked `not_applicable` (no fabricated request), OSV `200 {}` is **not** treated as safe -> `status=partial`, `security=unknown`, `vulnerability_count=None` | Live M3–M7 scan + `test_workspace_api.py` |
| **OSV timeout / `5xx`** | PyPI & GitHub results preserved, `status=partial`, `security=unknown`, `vulnerability_count=None` | `test_scan_integration.py` |
| **All 3 providers fail (`503`)** | `status=failed`, zero fabricated normalized rows, `security=unknown` | `test_scan_integration.py` |
| **OSV pagination overflow (>5 pages)** | Fails closed (`invalid_response`) rather than silently truncating advisories | `test_scheduler_and_recovery.py` |
| **Provider rate limits (`429` / GitHub `403` remaining `0`)** | Bounded retries (2 × `0.5s` backoff); classified as `rate_limited`, partial data preserved | `test_providers.py` |
| **Missing GitHub repo URL** | GitHub marked `not_applicable`, `repository_maintenance=unknown` (`completed` if PyPI/OSV ok) | `test_scan_integration.py` |
| **Unknown vulnerability severity** | Stored and rendered as `NULL` / `Unknown` (never invented CVSS scores) | Live (`41` NULL rows on `pillow 9.0.0`) |
| **Unauthorized / cross-org / cross-team access** | `401` unauthenticated, `403` insufficient role or unauthorized workspace switch, `404` cross-org lookup | Live prod checks + `test_auth_rbac.py` |
| **Duplicate or equivalent dependency** | `409 Conflict` within same team (e.g. `My_Package 1.0.0` vs `my-package 1`) | `test_api_integration.py` + `test_database_integration.py` |
| **Concurrent duplicate scan** | Partial unique index `uq_scan_runs_one_active_per_dependency` blocks overlap (`409`) | `test_scan_integration.py` |
| **Stale `running` scan** | Scheduler/CLI atomically marks orphaned scans older than `10m` as `failed` without touching healthy active scans | `test_scheduler_and_recovery.py` |

---

## 9. Local Development

### Prerequisites
- Python `3.12+`, Node.js `22+` (tested on `v24.13.0`), PostgreSQL `18` (native or Docker), Git.

### Option A — Native Development

```bash
git clone https://github.com/Likith-04/UpKeep.git
cd UpKeep

# Backend (http://localhost:8000)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # set DATABASE_URL, TEST_DATABASE_URL, SESSION_SECRET, optional Google OAuth / GITHUB_TOKEN
alembic upgrade head
alembic -x target=test upgrade head
psql "$DATABASE_URL" -f ../database/seed.sql   # optional synthetic local workspace seed (dev only!)
uvicorn app.main:app --reload --port 8000
```

In a second terminal:
```bash
# Frontend (http://localhost:5173)
cd frontend
npm ci
cp .env.example .env
npm run dev
```

### Option B — Docker Compose (PG 18 isolated from host port `5432`)

```bash
cp .env.example .env   # configure local-only random POSTGRES_PASSWORD and secrets
docker compose up --build
# Optional synthetic dev seed:
docker compose --profile seed run --rm seed
```
- App (Nginx same-origin `/api/` proxy): `http://localhost:8080`
- Backend readiness probe: `http://localhost:8001/api/health/ready`

### Optional Local Demo Provisioning
```bash
cp .env.demo.example .env.demo   # set local-only passwords (gitignored)
cd backend && .venv/bin/python -m app.cli_demo provision --env-file ../.env.demo --expires-days 30 --scan
```

### Running Tests & Security Audits
```bash
cd backend && .venv/bin/pytest -q
npm --prefix frontend test -- --run
cd frontend && ./node_modules/.bin/tsc -b --noEmit && npm run build
npm --prefix frontend audit --omit=dev && npm --prefix frontend audit
```

---

## 10. Testing & Evaluation

### Latest Verified Results
- **Backend (`pytest 9.2.0`):** **`121 passed, 3 warnings`** (`11.32s` — unit, PostgreSQL 18 integration, least-privilege role check, API, scan orchestration, workspace aggregates, Google OAuth/RBAC, join codes, demo auth/sandbox/rate-limit, scheduler/stale recovery, SPA serving). The 3 warnings are upstream deprecation notices (`StarletteDeprecationWarning` `httpx` -> `httpx2`, two `AuthlibDeprecationWarning` `httpx2` / `joserfc`).
- **Frontend (`Vitest 4.1.12` + React Testing Library):** **`15 passed`** (`2` files).
- **TypeScript + Vite production build:** Exit `0`.
- **Dependency audits:** **`0` vulnerabilities** in `npm audit` (prod & full) and **`No known vulnerabilities found`** in `pip-audit` (runtime & dev).
- **Secret check:** Zero tracked `.env*` files; `.env*` ignored by `.gitignore` and `.dockerignore`.

### Concise Evaluation Matrix (11 Cases — 5 Failure/Weak Cases)

| # | Case | Expected Behavior | Actual Behavior | Environment | Result |
| --- | --- | --- | --- | --- | --- |
| 1 | `pillow 9.0.0` | Fetch latest version, advisories, GitHub metrics | `completed`, latest `13.0.0`, `88` vulns (`41` NULL severity), `14,101` stars | Live dev & prod | Pass |
| 2 | `requests 2.19.0` | Outdated + vulnerable | `completed`, latest `2.34.2`, `10` vulns, `54,885` stars | Live dev & prod | Pass |
| 3 | `httpx 0.28.1` | Clean OSV + update available | `completed`, latest `0.29.0`, `0` vulns, `monitor` | Live dev & prod | Pass |
| 4 | `click 8.1.7` | Register & scan via browser | `completed` (`1.6s`), latest `8.5.1`, `0` vulns | Live M7 browser | Pass |
| 5 | `upkeep-nonexistent-pkg-999999 1.0.0` *(failure/weak)* | Never treat empty OSV as safe | `partial`, PyPI `404`, `security=unknown`, `count=None` | Live + `test_workspace_api.py` | Pass |
| 6 | OSV timeout *(failure)* | Preserve PyPI/GH; unknown security | `partial`, PyPI/GH persisted, `security=unknown` | `test_scan_integration.py` | Pass |
| 7 | All 3 providers `503` *(failure)* | Record failed scan, no fake rows | `failed`, zero fabricated normalized rows | `test_scan_integration.py` | Pass |
| 8 | Package missing GitHub URL *(weak metadata)* | Maintenance unknown, not abandoned | `completed`, GH `not_applicable`, `unknown` | `test_scan_integration.py` | Pass |
| 9 | OSV >5 pages *(failure)* | Do not silently truncate advisories | Fails closed as `invalid_response` | `test_scheduler_and_recovery.py` | Pass |
| 10 | Demo RBAC & cross-team switch *(security)* | Block unauthorized role/team actions | Mgr -> AI `403`, Mem1 POST `403`, Mem4 -> BE `403`, CSRF missing `403` | Live production HTTPS | Pass |
| 11 | Cloud Scheduler daily trigger | Authenticated `200`, unauth rejected | Unauth `403`; scheduled run `200` (`20ms`) in JSON logs | Live production GCP | Pass |

Complete milestone history: [docs/evaluation.md](docs/evaluation.md).

---

## 11. Production Cloud Deployment

Live environment in **`causal-block-518214-t8`** (`asia-south1`, Mumbai):

| Resource | Name / Identifier | Configuration |
| --- | --- | --- |
| **Cloud Run Service** | `upkeep` (`upkeep-00003-zp7`) | `1` vCPU, `1Gi` RAM, concurrency `10`, `min=0`, `max=3`, `PORT=8080`, `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`, non-root `uid=999`, `--no-access-log` |
| **Cloud SQL** | `upkeep-pg18` / DB `upkeep_prod` | `POSTGRES_18`, `ENTERPRISE`, `db-f1-micro` (`614.4 MiB`), `10 GB` `PD_SSD`, `ZONAL` (no HA/replicas), daily backup `02:00` (7 retained), empty Authorized Networks (Unix socket only) |
| **PostgreSQL Roles** | `upkeep_migrator`, `upkeep_app` | Both verified `NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOBYPASSRLS, NOINHERIT`, `member_of=[]`; `PUBLIC` revoked; default DML/sequence privileges granted to `upkeep_app` |
| **Cloud Run Jobs** | `upkeep-migrate`, `upkeep-demo-provision` | `alembic upgrade head` (head `0006`) and `cli_demo provision --production --scan` running as `upkeep-migrator` SA |
| **Artifact Registry** | `upkeep` (`asia-south1-docker.pkg.dev`) | Single-origin `linux/amd64` image (`upkeep:2108aa7c16197d55f165a1d21a83fefe670aa41b`, `sha256:a1c0cbf47ce01343cd54edacf9f3cc4633e00c3859ca7787a67b7c322bd66dbe`) |
| **Secret Manager** | 13 secrets (no values exposed) | 5 web secrets (`upkeep-runtime` SA), `MIGRATION_DATABASE_URL` + 7 `DEMO_*_PASSWORD` secrets (`upkeep-migrator` SA only) |
| **Cloud Scheduler** | `upkeep-scheduled-scans` | `0 3 * * *` (`Asia/Kolkata`), `POST /api/internal/scans/run` with `X-Scheduler-Secret` |
| **Cloud Monitoring** | `upkeep-prod-ready` | HTTPS uptime check on `/api/health/ready` every `5m` |
| **Service Accounts** | `upkeep-runtime`, `upkeep-migrator`, `upkeep-deployer` | Separate least-privilege IAM roles; zero service account JSON keys |
| **WIF Federation** | Pool `github-actions` / provider `github-oidc` | Restricted to `Likith-04/UpKeep` and `refs/heads/main` |
| **Budget Alert** | `UPkeep-Deployment-Budget` | `₹2,000/month`, `EXCLUDE_ALL_CREDITS`, scoped to project `408516373258`, actual-spend alerts at `25%`, `50%`, `75%`, `90%`, `100%` |

---

## 12. CI/CD Pipeline

- **CI workflow ([.github/workflows/ci.yml](.github/workflows/ci.yml)):** Runs on every push to `main` and pull request — **passed all 4 jobs on commit `2108aa7`** ([run `50617913268`](https://github.com/Likith-04/UpKeep/actions/runs/50617913268); prior green run on `6bca5f7`):
  1. `Backend tests, migrations & audit` (isolated `postgres:18` with explicit least-privilege `upkeep_test_user`, Alembic `upgrade head` + `check`, `pytest -q`, `pip-audit`).
  2. `Frontend tests, build & audit` (`npm ci`, Vitest, `tsc` + Vite build, `npm audit`).
  3. `Verify container builds` (builds root single-origin `Dockerfile`, `backend/Dockerfile`, and `frontend/Dockerfile`).
  4. `Lightweight secret & tracked-env check`.
- **Deploy workflow ([.github/workflows/deploy.yml](.github/workflows/deploy.yml)):** Uses **Workload Identity Federation** (no JSON keys) to build/push `linux/amd64`, run `upkeep-migrate`, deploy `upkeep`, and execute post-deploy smoke checks.
  - **Current status:** **OPERATIONAL — verified end-to-end via GitHub Actions** ([run `50619137963`](https://github.com/Likith-04/UpKeep/actions/runs/50619137963), `workflow_dispatch`, commit `2108aa7c16197d55f165a1d21a83fefe670aa41b`): all 12 steps succeeded, pushed image `sha256:a1c0cbf47ce01343cd54edacf9f3cc4633e00c3859ca7787a67b7c322bd66dbe` to Artifact Registry, ran migration `upkeep-migrate-lp2nl`, deployed Cloud Run revision **`upkeep-00003-zp7`**, and passed smoke checks.

---

## 13. Scalability & Monthly Cost

> **Honest capacity note:** The current assessment deployment has **not** been load-tested for 3,000 users. Below separates the actual live environment from a proposed ~3,000-user configuration.

| Dimension | A. Current Assessment Deployment | B. Proposed ~3,000-User Deployment |
| --- | --- | --- |
| **Workload assumptions** | Evaluators & light demos (<20 DAU, ~6–50 deps) | ~3,000 registered users, ~150–300 DAU, ~100 orgs / 300 teams, ~15,000 deps scanned daily |
| **Peak concurrency** | ~5–10 concurrent requests | ~30–60 concurrent requests |
| **Cloud Run** | `1` vCPU, `1Gi`, `min=0`, `max=3`, concurrency `10` | `1` vCPU, `1Gi`, `min=1` (optional), `max=10`, concurrency `20` |
| **DB connections** | `3 × (3 + 2) = 15` peak | `10 × (3 + 2) = 50` peak (staying inside `db-g1-small`+ limits) |
| **Cloud SQL PG 18** | `db-f1-micro` zonal, 10 GB SSD, no HA | `db-g1-small` or `db-custom-1-3840`, 20+ GB SSD (HA optional) |
| **External provider quota** | Unauthenticated GitHub (`60 req/hr`) | `GITHUB_TOKEN` PAT (`5,000 req/hr`) + staggered schedules / repo caching |
| **Est. Monthly Cost (`asia-south1`)** | **~\$11–\$17 / mo (~₹935–₹1,445)** *(within `₹2,000` budget; draws from free-trial credits)* | **~\$35–\$65 / mo** *(provisional; higher with HA)* |

**Known bottlenecks & next steps for 3,000 users:** Push workspace dependency search/status filters into SQL `WHERE` clauses above ~1,000 deps/team, add Cloud Tasks if users trigger large bulk scans, add periodic cleanup for expired `sessions`/`oauth_states`, and add `GITHUB_TOKEN` + caching for shared GitHub repos.

---

## 14. Security, Safety & Limitations

- **Controls:** No hardcoded secrets; `.env*` ignored in Git and `.dockerignore`; secret fields marked `repr=False`; structured log redaction; `HttpOnly` / `SameSite=Lax` / `Secure` cookies; HMAC CSRF verification; pre-auth login Origin check; Argon2id + timing equalization; SSRF-safe fixed GitHub API host (`follow_redirects=False`); bounded response sizes (`5 MiB`) and OSV pagination (`5` pages); least-privilege DB roles with empty Authorized Networks; strict `organizations.is_demo` sandbox isolation.
- **Known limitations:**
  1. Single-zone `db-f1-micro` has no high availability (acceptable for assessment).
  2. Live Google OAuth browser callback requires adding the production redirect URI in Google Cloud Console (configured in backend; awaiting final manual Console addition & browser round-trip check).
  3. Unauthenticated GitHub REST limit (`60 req/hr`) applies until a `GITHUB_TOKEN` secret is optionally added.
  4. No automated TTL cleanup job yet for expired `sessions`, consumed `oauth_states`, or old attempt logs.
  5. Three minor upstream deprecation warnings (`StarletteDeprecationWarning` / `AuthlibDeprecationWarning`).

Full details: [docs/security.md](docs/security.md).

---

## 15. Monitoring & Maintenance

- **Health endpoints:** `GET /api/health` (liveness) and `GET /api/health/ready` (database connectivity check; returns `503` safe JSON when unreachable).
- **Logging & monitoring:** Single-line JSON logs to stdout (`X-Request-ID`, redacted secrets) ingested by Google Cloud Logging, `--no-access-log` enabled, HTTPS uptime check `upkeep-prod-ready`, daily Cloud Scheduler job `upkeep-scheduled-scans`, and ₹2,000 budget alerts (25% / 50% / 75% / 90% / 100%).
- **Backups:** Automated daily Cloud SQL backups at `02:00`, 7 retained backups.
- **Instant rollback:**
  ```bash
  gcloud run services update-traffic upkeep --region=asia-south1 \
    --project=causal-block-518214-t8 --to-revisions=<PREVIOUS_REVISION>=100
  ```
- **Disable demo access after assessment:** Set `DEMO_LOGIN_ENABLED=false` on Cloud Run and execute `gcloud run jobs execute upkeep-demo-provision --region=asia-south1 --args="-m,app.cli_demo,disable"`.

Full troubleshooting & runbook: [docs/operations.md](docs/operations.md).

---

## 16. Assignment Deliverables Matrix

| Assignment Requirement | Implementation | Documentation / Source | Verification Evidence |
| --- | --- | --- | --- |
| 3 independent external providers | PyPI, OSV.dev, GitHub | [backend/app/services/providers/](backend/app/services/providers/) | Live 6/6 prod scans (`88` advisories) + `test_providers.py` |
| Automated collection & processing | Daily Cloud Scheduler + CLI + stale recovery | [scheduler_service.py](backend/app/services/scheduler_service.py), [docs/workflow.md](docs/workflow.md) | Cloud Scheduler `200` log + `test_scheduler_and_recovery.py` |
| Raw & processed data separation | `raw_api_responses` (`JSONB`) + 3 normalized tables | [database/migrations/](database/migrations/versions/) | `test_database_integration.py` + `test_scan_integration.py` |
| Database schema, seed & SQL JOINs | 17 tables, `0001`–`0006`, seed, aggregate SQL | [database/seed.sql](database/seed.sql), [database/queries/dependency_summary.sql](database/queries/dependency_summary.sql) | Alembic `upgrade head` + `alembic check` + SQL test |
| Orgs, teams & Admin/Manager/Member RBAC | Multi-tenant memberships, join codes, sandbox | [docs/security.md](docs/security.md), [orgs.py](backend/app/api/routes/orgs.py) | Live prod RBAC checks + `test_auth_rbac.py` + `test_onboarding_and_join_codes.py` |
| Google OAuth + Assessor access | `authlib` OIDC + restricted Argon2id Demo Access | [auth.py](backend/app/api/routes/auth.py), [cli_demo.py](backend/app/cli_demo.py) | Live demo login + `302` OAuth start + `test_demo_auth.py` |
| Automated testing & evaluation | pytest + Vitest + RTL + live matrix | [docs/evaluation.md](docs/evaluation.md) | `121` backend + `15` frontend passed; `0` audit vulns |
| Architecture & technical decisions | Modular monolith + `DEC-001`–`DEC-051` | [docs/architecture.md](docs/architecture.md), [UPkeep_DECISION_LOG.md](UPkeep_DECISION_LOG.md) | Diagrams in README + decision log |
| AI-assisted working log (max 1 page) | Concise log of AI usage & real catches | [docs/ai-working-log.md](docs/ai-working-log.md) | 28 lines (<= 1 page) |
| Managed cloud deployment & CI/CD | Cloud Run + Cloud SQL PG 18 + WIF CI/CD | [docs/deployment.md](docs/deployment.md), [Dockerfile](Dockerfile), [.github/workflows/](.github/workflows/) | Live HTTPS URL (`upkeep-00003-zp7`) + CI [`50617913268`](https://github.com/Likith-04/UpKeep/actions/runs/50617913268) + Deploy [`50619137963`](https://github.com/Likith-04/UpKeep/actions/runs/50619137963) |
| Monitoring, maintenance & scaling | Health probes, JSON logs, uptime, 3k-user estimate | [docs/operations.md](docs/operations.md), [docs/deployment.md](docs/deployment.md) | Uptime check `upkeep-prod-ready` + ₹2,000 budget |

---

## 17. Demo Video

> **Pending recording:** The final demo video link will be added here before submission. No placeholder URL has been fabricated.
