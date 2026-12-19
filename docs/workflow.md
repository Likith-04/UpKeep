# UPkeep V1 Dependency Monitoring Workflow

This document tracks the **actual** end-to-end dependency monitoring workflow for V1. It will be updated as each milestone is implemented and verified.

> **Status at M0:** Design blueprint established. Implementation begins in `M1` (app foundation) and scan orchestration lands in `M6`.

## End-to-End Scan Workflow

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

## Planned API Surface (V1)

- `GET /api/health` — backend health check (`M1`)
- `POST /api/dependencies` — register a dependency (`M2+`)
- `POST /api/dependencies/{dependency_id}/scan` — trigger the 3-provider scan (`M6`)
- `GET /api/dependencies` — list dependencies and latest summaries (`M6`)
- `GET /api/dependencies/{dependency_id}` — dependency details, vulnerabilities, repo health, indicators (`M6`)
- `GET /api/dependencies/{dependency_id}/scans` — scan history (`M6`)
