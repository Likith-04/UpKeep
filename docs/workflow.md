# UPkeep V1 Dependency Monitoring Workflow

This document tracks the **actual** end-to-end dependency monitoring workflow for V1. It will be updated as each milestone is implemented and verified.

> **Status at M7 Completion:** The full React + TypeScript dashboard (`Overview`, `Dependencies`, `Dependency Details`, `Security`, `Activity`, `Settings`) is connected end-to-end to FastAPI, PostgreSQL 18.4, PyPI, OSV.dev, and GitHub, including corrected unknown-security semantics when PyPI cannot confirm package existence (`DEC-035`).

- **Nonexistent package safety rule:** If PyPI fails (`404`/error) and OSV returns `0` advisories, `security` is reported as **`unknown`** (`vulnerability_count = NULL`, `overall_indicator = "incomplete_assessment"`) — never `no_known_vulnerabilities`.

## Additional M7 Workspace Endpoints
- `GET /api/workspace/summary` — single batched server-side aggregation + 5 recent scans (`DEC-034`)
- `GET /api/workspace/security` — paginated latest-scan-only findings (supports `severity=UNKNOWN`)
- `GET /api/workspace/activity` — paginated scan timeline with durations & provider outcomes
- `GET /api/dependencies` — enriched with batched `latest_scan` summary + `search` / `status` filters

### Scan Status Transition Rules
- `running` (claimed atomically in TX 1; blocked by partial unique index if already active)
- `running → completed`: PyPI OK **AND** OSV OK **AND** (GitHub OK **OR** GitHub `not_applicable`).
- `running → partial`: At least one provider succeeded, and at least one applicable provider failed/unavailable.
- `running → failed`: No provider succeeded (or unexpected internal error via fallback safety net).

### Health Indicator Rules (Heuristic — Not an Official Rating)
- **Security:** `vulnerabilities_detected` (OSV OK, >0), `no_known_vulnerabilities` (OSV OK, 0), `unknown` (OSV failed/missing, count=`NULL`).
- **Version freshness (PEP 440):** `up_to_date`, `update_available`, `ahead_of_latest`, `unknown`.
- **Repository maintenance:** `archived`, `recently_active` (≤ `REPO_INACTIVITY_THRESHOLD_DAYS`, default `365`), `inactive` (> `365`), `unknown`.
- **Overall indicator:** `needs_attention` (known vulns) > `incomplete_assessment` (any `unknown`) > `monitor` (archived/inactive/update available) > `healthy`.

## M2 Dependency Registration & Readiness Workflow

```mermaid
flowchart LR
    C["Client"] -->|"GET /api/health"| L["Liveness (200)\nDB-independent"]
    C -->|"GET /api/health/ready"| R["SELECT 1 Probe\n200 ready | 503 not_ready"]
    C -->|"POST /api/dependencies"| ENV{"APP_ENV in\n(development, test)?"}
    ENV -->|"No"| F403["403 Forbidden\n(Fail closed)"]
    ENV -->|"Yes"| WS{"Dev org/team\nexists?"}
    WS -->|"No"| F503["503 Service Unavailable"]
    WS -->|"Yes"| NORM["Validate & normalize\nPEP 508 + PEP 440"]
    NORM -->|"Invalid"| F422["422 Unprocessable Content"]
    NORM -->|"Valid"| DB["INSERT into dependencies\n(DB UNIQUE constraint)"]
    DB -->|"OK"| F201["201 Created"]
    DB -->|"IntegrityError"| F409["409 Conflict (rollback)"]
```

## M2 Database Migration & Testing Workflow

```mermaid
flowchart LR
    ENV["backend/.env\n(DATABASE_URL / TEST_DATABASE_URL)"] --> CFG["core/config.py\n(Settings)"]
    CFG --> ALEMBIC["backend/alembic.ini\n-> database/migrations/env.py"]
    ALEMBIC -->|"alembic upgrade head"| DEV[("upkeep_dev\n(upkeep_dev_user)")]
    ALEMBIC -->|"alembic -x target=test upgrade head\n+ _test safety guard"| TEST[("upkeep_test\n(upkeep_test_user)")]
    TEST --> INTEG["pytest -m integration\n(rollback-isolated sessions)"]
```

- **Unit tests (`pytest -m "not integration"`):** Run offline with zero database dependency.
- **Integration tests (`pytest -m integration`):** Require `TEST_DATABASE_URL` pointing to an isolated `*_test` database and verify `upgrade -> downgrade -> upgrade`, isolation, constraints, JSONB, rollback, and cascades.
- **Future CI/CD:** GitHub Actions will spin up a disposable PostgreSQL service container and run migrations as a controlled step prior to tests/deployment.

---

## Implemented M1 Workflow: Frontend-to-Backend Health Check

```mermaid
sequenceDiagram
    participant U as User (Browser)
    participant A as App.tsx / Dashboard.tsx
    participant S as services/api.ts
    participant B as FastAPI (GET /api/health)

    U->>A: Load http://localhost:5173
    A->>A: Set state = "loading" (LoadingState, Retry disabled)
    A->>S: fetchBackendHealth()
    S->>B: GET {VITE_API_BASE_URL}/api/health (5s timeout)

    alt Valid 200 JSON matching HealthResponse
        B-->>S: 200 OK {"status":"healthy","application":"UPkeep API","version":"0.1.0"}
        S-->>A: Parsed HealthResponse
        A->>A: Set state = "connected", record lastCheckedAt
    else Network error / timeout / non-200 / invalid shape
        B--xS: Failure or malformed response
        S-->>A: Throw ApiError
        A->>A: Set state = "disconnected", clear health, show error alert
    end

    opt User clicks Retry
        U->>A: Click Retry
        A->>S: Perform fresh fetchBackendHealth() request
    end
```

- There is **no background polling** and **no mock fallback** on failure.
- Note: In React development mode, `StrictMode` triggers two initial requests on mount.

---

## Planned End-to-End Dependency Scan Workflow (M2–M6)

```mermaid
flowchart TD
    A["User enters package name & installed version"] --> B["Frontend validates input"]
    B --> C["POST /api/dependencies (and/or /scan)"]
    C --> D["FastAPI validates request via Pydantic"]
    D --> E["Create dependency & scan_run records"]

    E --> F["Fetch PyPI metadata\nGET pypi.org/pypi/{pkg}/json"]
    E --> G["Fetch OSV vulnerabilities\nPOST api.osv.dev/v1/query"]

    F --> F1{"PyPI succeeded?"}
    F1 -->|"Yes"| F2["Store raw PyPI JSON & extract metadata + GitHub URL"]
    F1 -->|"No"| F3["Record PyPI failure in raw_api_responses"]

    F2 --> H{"GitHub URL found?"}
    H -->|"Yes"| I["Fetch GitHub repo metadata\nGET api.github.com/repos/{owner}/{repo}"]
    H -->|"No"| J["Record GitHub status as unavailable (no repo URL)"]
    F3 --> J

    I --> I1{"GitHub succeeded?"}
    I1 -->|"Yes"| I2["Store raw GitHub JSON & normalized repo health"]
    I1 -->|"No"| I3["Record GitHub failure in raw_api_responses"]

    G --> G1{"OSV succeeded?"}
    G1 -->|"Yes"| G2["Store raw OSV JSON & normalized vulnerabilities (0 rows = clean)"]
    G1 -->|"No"| G3["Record OSV failure in raw_api_responses"]

    F2 & F3 & G2 & G3 & I2 & I3 & J --> K["Persist normalized records & evaluate health indicators"]
    K --> L{"Overall scan outcome"}
    L -->|"All applicable succeeded"| M1["completed"]
    L -->|"Some succeeded, some failed"| M2["partial"]
    L -->|"All failed"| M3["failed"]

    M1 & M2 & M3 --> N["Update scan_run record & return result to frontend"]
    N --> O["Dashboard displays status, data & unavailable indicators"]
```

## Failure-Handling Contract

Each external provider call is isolated so one outage never hides data from the others:

| Scenario | Saved Data | Scan Status | UI Behavior |
| --- | --- | --- | --- |
| PyPI OK, OSV OK, GitHub OK | All 3 raw + normalized records | `completed` | Full metadata, vulnerability status, repo health |
| PyPI OK, OSV OK (0 advisories), GitHub fails (e.g. 403 rate limit) | PyPI + OSV preserved; GitHub failure logged | `partial` | Security shown as no known advisories; GitHub shown as `Unavailable` |
| PyPI OK (no GitHub URL), OSV OK | PyPI + OSV preserved; GitHub skipped with reason | `completed` or `partial` (to be finalized in M6) | GitHub shown as `No GitHub repository found` |
| PyPI OK, OSV fails (timeout / 5xx) | PyPI (+ GitHub if available) preserved; OSV failure logged | `partial` | Security **never** shown as clean — marked `Unknown / Lookup failed` |
| Package not found on PyPI (404) | PyPI failure logged; OSV still queried or handled per M6 rules | `partial` or `failed` | Explicit error surfaced to user |

## API Surface (V1)

- `GET /` — API welcome message and running status (**implemented M1**)
- `GET /api/health` — database-independent backend liveness (**implemented M1**)
- `GET /api/health/ready` — lightweight PostgreSQL readiness check (`200` / `503`, **implemented M2**)
- `POST /api/dependencies` — validate, normalize, and register a dependency in the dev workspace (**implemented M2**; PyPI existence check starts in M3)
- `GET /api/dependencies` — paginated deterministic listing scoped to dev workspace (**implemented M2**)
- `GET /api/dependencies/{dependency_id}` — retrieve a dependency scoped to dev workspace (**implemented M2**)
- `POST /api/dependencies/{dependency_id}/scans` — trigger synchronous 3-provider scan (**implemented M3–M6**; returns `201` / `409` / `404` / `403` / `503`)
- `GET /api/dependencies/{dependency_id}/scans` — paginated scan history (**implemented M3–M6**)
- `GET /api/dependencies/{dependency_id}/scans/latest` — latest scan + normalized results + health indicators (**implemented M3–M6**; registered before `/{scan_id}`)
- `GET /api/dependencies/{dependency_id}/scans/{scan_id}` — specific scan + normalized results + health indicators (**implemented M3–M6**)
