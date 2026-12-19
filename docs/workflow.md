# UPkeep V1 Dependency Monitoring Workflow

This document tracks the **actual** end-to-end dependency monitoring workflow for V1. It will be updated as each milestone is implemented and verified.

> **Status at M1:** The frontend-to-backend health-check workflow below is **implemented and verified**. The full dependency scan orchestration blueprint follows and lands incrementally across `M2`–`M6`.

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

- `GET /` — API welcome message and running status (**implemented in M1**)
- `GET /api/health` — backend process health check (**implemented in M1**; does not check DB/providers yet)
- `POST /api/dependencies` — register a dependency *(planned M2+)*
- `POST /api/dependencies/{dependency_id}/scan` — trigger the 3-provider scan *(planned M6)*
- `GET /api/dependencies` — list dependencies and latest summaries *(planned M6)*
- `GET /api/dependencies/{dependency_id}` — dependency details, vulnerabilities, repo health, indicators *(planned M6)*
- `GET /api/dependencies/{dependency_id}/scans` — scan history *(planned M6)*
