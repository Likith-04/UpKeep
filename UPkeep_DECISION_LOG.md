# UPkeep Technical Decision Log

This log records meaningful architectural, technical, security, database, API, testing, and workflow decisions made while building UPkeep V1. Entries are appended chronologically — existing history is preserved.

---

## DEC-001 — Simple Two-Tier Frontend/Backend Architecture (No Distributed Infrastructure)

- **Date:** 2026-12-19
- **Development Milestone:** M0 — Project inspection and setup
- **Problem or Context:** UPkeep V1 must deliver a complete, maintainable dependency monitoring workflow for a single developer that can be cleanly demonstrated and explained in an interview.
- **Options Considered:**
  1. Simple React SPA + FastAPI modular monolith + PostgreSQL.
  2. Microservices (separate PyPI, OSV, GitHub, and scoring services).
  3. Event-driven architecture with Redis/Celery background workers.
- **Final Decision:** Option 1 — a simple React (Vite + TypeScript) frontend communicating over REST with a single FastAPI backend that owns provider integrations, processing, validation, and PostgreSQL persistence.
- **Why the Decision Was Selected:** Matches V1 scale, keeps debugging and testing straightforward, enforces a clear security/ownership boundary (frontend never calls external provider APIs directly), and avoids premature operational complexity.
- **Alternatives Rejected and Why:**
  - *Microservices:* Unnecessary network, deployment, and contract overhead for one developer and three HTTP calls.
  - *Redis/Celery workers:* Synchronous scans across three lightweight APIs are fast enough for V1; queues can be added later if batch/scheduled scanning is introduced.
- **Trade-offs and Limitations:** Long or stalled external API calls affect request latency, mitigated by explicit `httpx` timeouts per provider. Not designed for thousands of concurrent bulk scans in V1.
- **Validation Performed:** Architectural plan reviewed against V1 scope and constraints. Runtime validation will begin in M1.
- **Status:** Final (for V1)

---

## DEC-002 — Repository Layout and Single Migrations Directory

- **Date:** 2026-12-19
- **Development Milestone:** M0 — Project inspection and setup
- **Problem or Context:** The proposed layout places `database/migrations/` at the repository root alongside `backend/` and `frontend/`. Alembic defaults to `backend/alembic/` unless configured otherwise.
- **Options Considered:**
  1. Keep `database/migrations/` at root and point Alembic's `script_location` to it (planned for M2).
  2. Duplicate migrations inside `backend/alembic/`.
  3. Move all database assets under `backend/alembic/` and omit `database/`.
- **Final Decision:** Option 1 — preserve the single top-level `database/migrations/` directory and configure `backend/alembic.ini` to target it in M2. Also keep `backend/app/services/providers/` strictly isolated from orchestration and route layers.
- **Why the Decision Was Selected:** Keeps one source of truth for schema migrations, preserves the planned root layout, and makes database artifacts immediately discoverable.
- **Alternatives Rejected and Why:**
  - *Duplicating directories:* Causes confusion over which folder holds active migrations.
  - *Omitting `database/`:* Deviates from the agreed root layout without a strong technical benefit.
- **Trade-offs and Limitations:** Alembic commands run from `backend/` will reference `../database/migrations`, which must be documented in M2 setup instructions.
- **Validation Performed:** Directory skeleton created in M0. Alembic configuration itself is pending M2.
- **Status:** Provisional (will be validated when Alembic is wired up in M2)

---

## DEC-003 — Separate Raw API Response Storage and Normalized Domain Tables

- **Date:** 2026-12-19
- **Development Milestone:** M0 — Project inspection and setup
- **Problem or Context:** External providers (PyPI, OSV.dev, GitHub) return large, evolving JSON payloads. The application needs both fast, structured queries for the dashboard and an auditable record of exactly what each provider returned (including failures).
- **Options Considered:**
  1. Store only normalized fields.
  2. Store only raw JSON blobs and parse them on every read.
  3. Store raw API responses in `raw_api_responses` separately from normalized tables (`package_metadata`, `vulnerabilities`, `repository_health`) and scan history (`scan_runs`).
- **Final Decision:** Option 3 — dual persistence using separate raw and normalized PostgreSQL tables, managed strictly via Alembic migrations (no uncontrolled `Base.metadata.create_all()` on startup).
- **Why the Decision Was Selected:** Preserves auditability and enables reprocessing if normalization or health scoring rules change, while keeping application queries fast, typed, and relational. Failed HTTP calls are recorded accurately without fabricating success payloads.
- **Alternatives Rejected and Why:**
  - *Normalized only:* Loses upstream details needed for debugging schema changes or future scoring improvements.
  - *Raw JSON only:* Slows queries, complicates typing, and leaks provider-specific shapes into API/UI code.
- **Trade-offs and Limitations:** Uses more database storage per scan and requires clear write ordering inside the scan workflow.
- **Validation Performed:** Planned schema design documented in M0; SQLAlchemy models and migrations pending M2.
- **Status:** Final (schema column refinements allowed in M2)

---

## DEC-004 — Partial-Failure Tolerance Across Independent Providers

- **Date:** 2026-12-19
- **Development Milestone:** M0 — Project inspection and setup
- **Problem or Context:** A dependency scan depends on three external APIs (PyPI, OSV.dev, GitHub) with different availability and rate-limit profiles. One failing provider should not discard valid results from the others or falsely look "clean."
- **Options Considered:**
  1. Fail the entire scan if any provider fails (all-or-nothing).
  2. Catch exceptions silently and default missing data to healthy/empty.
  3. Isolate each provider call, persist successful and failed outcomes independently, mark the scan as partial when some succeed and some fail, and display unavailable fields explicitly as `Unknown` / `Unavailable`.
- **Final Decision:** Option 3 — independent per-provider error handling with explicit scan and provider statuses.
- **Why the Decision Was Selected:** Directly prevents silent false negatives (e.g., an OSV outage must never look like "0 vulnerabilities") and ensures resilience against GitHub rate limits or packages without a GitHub repository.
- **Alternatives Rejected and Why:**
  - *All-or-nothing:* Too brittle; a GitHub rate limit would hide critical OSV advisories.
  - *Silent defaults:* Misleading and unsafe for a security monitoring tool.
- **Trade-offs and Limitations:** Requires explicit status modeling (`success`, `partial`, `failed` / `unavailable`, `unknown`) across backend schemas, database rows, and frontend components.
- **Validation Performed:** Documented in `docs/workflow.md`. Automated fault-injection tests pending M3–M6.
- **Status:** Final

---

## DEC-005 — Secret Management and Git Checkpoint Workflow

- **Date:** 2026-12-19
- **Development Milestone:** M0 — Project inspection and setup
- **Problem or Context:** Upcoming milestones will require sensitive configuration (`DATABASE_URL`, optional `GITHUB_TOKEN`). Committing secrets to Git or losing work across large unreviewed commits increases risk.
- **Options Considered:**
  1. Store configuration in code with environment overrides.
  2. Use untracked `.env` files ignored by `.gitignore`, track only `.env.example` templates with placeholder values, and commit/push after each tested milestone.
- **Final Decision:** Option 2 — strict `.gitignore` excluding `.env`, `.env.*` (except `.env.example`), keys/certs, local DB dumps, and caches; milestone-gated commits reviewed before pushing to GitHub.
- **Why the Decision Was Selected:** Eliminates accidental secret exposure while keeping configuration transparent for setup. Progressive commits make review and rollback easy.
- **Alternatives Rejected and Why:**
  - *Config in code:* High risk of leaking credentials and breaks across environments.
- **Trade-offs and Limitations:** Developers must manually create local `.env` files from `.env.example` before running M2+.
- **Validation Performed:** Verified in M0 via `git check-ignore` on sample `.env`, `.env.local`, and `backend/.env` paths while confirming `backend/.env.example` is tracked.
- **Status:** Final

---

## DEC-006 — Testing Strategy (Mocked Unit Tests + Controlled Live Integration Checks)

- **Date:** 2026-12-19
- **Development Milestone:** M0 — Project inspection and setup
- **Problem or Context:** Automated test suites that call live PyPI, OSV.dev, and GitHub endpoints are slow, flaky, and vulnerable to rate limits or changing advisory data.
- **Options Considered:**
  1. Hit live APIs in all automated tests.
  2. Mock HTTP responses in automated unit/workflow tests (`pytest`) and frontend tests (`Vitest` + React Testing Library), and run controlled live API tests manually during integration validation (M3–M5, M8).
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Keeps automated tests deterministic, fast, and runnable offline while still proving real external API integration against actual responses.
- **Alternatives Rejected and Why:**
  - *Live-only tests:* Unreliable in CI/offline environments and cannot reliably trigger edge cases like 500s, timeouts, or 403 rate limits.
- **Trade-offs and Limitations:** Mocks can drift from real API payload changes; mitigated by storing real payloads during manual checks and updating fixtures if provider schemas change.
- **Validation Performed:** Strategy established in M0; test suites begin in M1.
- **Status:** Final

---

## DEC-007 — Provisional Heuristic Health Indicator Approach

- **Date:** 2026-12-19
- **Development Milestone:** M0 — Project inspection and setup
- **Problem or Context:** The dashboard needs understandable dependency health indicators covering security, version freshness, and upstream maintenance without presenting an arbitrary number as an official rating.
- **Options Considered:**
  1. Single weighted score immediately (50% Security / 25% Freshness / 25% Maintenance).
  2. Individual dimension statuses first, paired with an optional transparent heuristic aggregate score finalized in M6 where critical known vulnerabilities override a high aggregate score and missing data stays `Unknown`.
- **Final Decision:** Option 2 (provisional until M6).
- **Why the Decision Was Selected:** Prevents misleading scores before real PyPI/OSV/GitHub data shapes are validated and ensures the UI explicitly labels indicators as heuristic prioritization signals.
- **Alternatives Rejected and Why:**
  - *Opaque score upfront:* Risks hiding critical vulnerabilities or unavailable provider responses behind a reassuring average.
- **Trade-offs and Limitations:** Exact thresholds and weighting edge cases (e.g., when GitHub data is unavailable) are intentionally deferred to M6 after seeing real provider responses.
- **Validation Performed:** Pending M6.
- **Status:** Provisional


---

## DEC-008 — FastAPI App Factory, `pydantic-settings`, and Explicit CORS Policy

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Basic application foundation
- **Problem or Context:** The backend needs typed, environment-driven configuration, clean separation between app wiring and route modules, safe HTTP error handling, and browser CORS access for the local Vite dev server without wildcard permissions. M0's `backend/.env.example` used `ALLOWED_ORIGINS` and omitted `APP_VERSION`.
- **Options Considered:**
  1. Hardcoded constants and inline routes in `main.py` with `allow_origins=["*"]`.
  2. `pydantic-settings` `Settings` class, `create_app()` factory, centralized `CORSMiddleware` rejecting wildcard `*` when credentials are enabled, and clean JSON exception handlers (no stack trace leaks).
- **Final Decision:** Option 2. Renamed `ALLOWED_ORIGINS` to `BACKEND_CORS_ORIGINS` and added `APP_VERSION=0.1.0` in `backend/.env.example` (keeping M2/M3–M5 variables commented as unused in M1). Added `backend/app/core/config.py`, `backend/app/schemas/health.py`, and `backend/app/api/routes/health.py`.
- **Why the Decision Was Selected:** Makes the backend easy to test with fresh `TestClient` instances, validates CORS configuration at startup (accepts either a comma-separated string or JSON list and forbids `*`), keeps secrets/tracebacks out of HTTP responses, and uses `jsonable_encoder` in validation errors so Pydantic v2 error contexts serialize safely.
- **Alternatives Rejected and Why:**
  - *Wildcard CORS with credentials:* Unsafe and invalid under browser CORS specs.
  - *Hardcoded config:* Prevents clean environment overrides for later staging/deployment.
- **Trade-offs and Limitations:** `GET /api/health` currently checks only whether the FastAPI process is running; database and external provider checks are deferred until M2–M6 so the endpoint never reports false health.
- **Validation Performed:** Validated with 9 passing `pytest` tests (including CORS allowed/blocked origins, wildcard rejection, and 500 stack-trace masking) and live `curl -i` checks against Uvicorn.
- **Status:** Final (for V1 foundation)

---

## DEC-009 — Frontend Stack with Tailwind CSS v4 Vite Plugin

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Basic application foundation
- **Problem or Context:** Setting up the React + TypeScript + Vite frontend with Tailwind CSS using current supported conventions rather than outdated Tailwind v3 PostCSS boilerplate.
- **Options Considered:**
  1. Tailwind CSS v3 with `tailwind.config.js` and `postcss.config.js`.
  2. Tailwind CSS v4 with the official `@tailwindcss/vite` plugin and `@import "tailwindcss";` in `src/index.css`.
- **Final Decision:** Option 2 (`vite` + `@vitejs/plugin-react` + `@tailwindcss/vite`, React 19, TypeScript 5.8, and `lucide-react` icons). No large component library was added in M1.
- **Why the Decision Was Selected:** Matches Tailwind's current official Vite guide, removes unnecessary config files, builds fast, and keeps dependencies minimal.
- **Alternatives Rejected and Why:**
  - *Tailwind v3 config:* Deprecated pattern with extra boilerplate files.
  - *Full UI kit upfront:* Unneeded weight for M1's layout and health card.
- **Trade-offs and Limitations:** `shadcn/ui` can be introduced selectively in M7 when forms, tables, and dialogs need accessible primitives. `npm install` reported 3 vulnerabilities in the dependency tree (to review with `npm audit` before production deployment).
- **Validation Performed:** Verified via `npm run build` (`vite v6.4.6` built `dist/assets/index-*.css` and JS cleanly in 673ms) and live browser rendering check at `1280x800` and `769x812`.
- **Status:** Final

---

## DEC-010 — Typed Fetch API Client with Runtime Response Validation

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Basic application foundation
- **Problem or Context:** The frontend must communicate with FastAPI's `GET /api/health` endpoint honestly — distinguishing loading, connected, and disconnected states without falling back to fake data, hanging indefinitely, or treating an unexpected 200 payload (e.g., proxy HTML) as healthy.
- **Options Considered:**
  1. Install `axios` and call it directly inside `Dashboard.tsx`.
  2. Small native `fetch` wrapper in `frontend/src/services/api.ts` using `AbortController` (5s timeout), typed `HealthResponse`, runtime shape validation (`isValidHealthResponse`), and explicit `ApiError`.
- **Final Decision:** Option 2. One initial request on mount plus an explicit **Retry** button (no continuous polling).
- **Why the Decision Was Selected:** Zero extra HTTP library dependencies, clear separation between UI and networking, guarantees malformed JSON or wrong shapes trigger the `disconnected` state, and prevents silent false positives.
- **Alternatives Rejected and Why:**
  - *`axios`:* Unnecessary dependency when native `fetch` covers M1–M7 needs.
  - *Continuous polling:* Unnecessary background traffic for M1 foundation verification.
- **Trade-offs and Limitations:** In development mode, React `StrictMode` mounts `App` twice and triggers two initial `GET /api/health` requests (observed in Uvicorn logs). This is expected dev-only behavior and does not occur in production builds.
- **Validation Performed:** Covered by `src/services/api.test.ts` (3 tests), `src/App.test.tsx` (5 tests), and live browser verification including Retry click.
- **Status:** Final

---

## DEC-011 — Client-Side Environment Configuration (`VITE_API_BASE_URL`)

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Basic application foundation
- **Problem or Context:** The frontend must know the FastAPI base URL without hardcoding it across components or risking accidental exposure of backend secrets.
- **Options Considered:**
  1. Hardcode `http://localhost:8000` inside `api.ts`.
  2. Configure `VITE_API_BASE_URL=http://localhost:8000` in `frontend/.env.example` (defaulting to `http://localhost:8000` if unset locally) and document that `VITE_*` values are public browser bundle values.
- **Final Decision:** Option 2. Added `frontend/.env.example`, excluded `frontend/.env` via root `.gitignore`.
- **Why the Decision Was Selected:** Makes switching backend URLs straightforward across environments while reinforcing the security rule that secrets belong exclusively in the backend.
- **Alternatives Rejected and Why:**
  - *Hardcoded URL:* Requires source edits for non-local environments.
- **Trade-offs and Limitations:** Vite embeds `VITE_*` values at build time, so changing environments requires rebuilding for production bundles.
- **Validation Performed:** Verified `frontend/.env` is ignored and `frontend/.env.example` is tracked via `git check-ignore -v`.
- **Status:** Final

---

## DEC-012 — M1 Testing and Type-Checking Configuration

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Basic application foundation
- **Problem or Context:** Both backend and frontend need fast, repeatable, offline automated tests, and Vite alone does not run full TypeScript type checking.
- **Options Considered:**
  1. Run `vite build` alone and invoke `python -m pytest` manually.
  2. Add `backend/pyproject.toml` (`pythonpath = ["."]`, `testpaths = ["tests"]`) so `pytest -v` works directly, configure `Vitest` + React Testing Library + `jsdom` in `frontend/vite.config.ts`, and wire `npm run build` to run `tsc -b --noEmit && vite build` (plus standalone `npm run typecheck`).
- **Final Decision:** Option 2. Mocked HTTP responses are used strictly in automated tests; live browser + `curl` checks validate real communication.
- **Why the Decision Was Selected:** Ensures `pytest -v` works out of the box, catches TypeScript errors before bundling, and keeps automated suites fast and deterministic per `DEC-006`.
- **Alternatives Rejected and Why:**
  - *`vite build` without `tsc`:* Silently ships type errors.
- **Trade-offs and Limitations:** `fastapi.testclient` emits a Starlette deprecation warning recommending `httpx2` instead of `httpx`; kept `httpx` in M1 since `httpx` is also our planned provider HTTP client for M3–M5.
- **Validation Performed:** `pytest -v` (9 passed), `npm test` (8 passed across 2 files), `tsc -b --noEmit && vite build` (exit 0).
- **Status:** Final

---

## DEC-013 — Honest M1 Dashboard Scope (No Fake Metrics or Stub Pages)

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Basic application foundation
- **Problem or Context:** The dashboard layout includes navigation for `Overview`, `Dependencies`, `Security`, and `Activity`, but only the backend health check exists in M1.
- **Options Considered:**
  1. Populate placeholder charts, counts, and sample dependency rows.
  2. Keep only `Overview` active, mark future navigation items as disabled with a `Soon` badge, and show a clear empty-workspace message for dependency registration.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Keeps every visible number and status on screen 100% genuine (fetched from `/api/health`) and avoids misleading mock dashboards.
- **Alternatives Rejected and Why:**
  - *Fake metrics:* Violates V1 truthfulness guidelines and obscures real integration status.
- **Trade-offs and Limitations:** Only one route/view is interactive until M7.
- **Validation Performed:** Verified visually in the live desktop browser screenshot (`1280x800`).
- **Status:** Final


---

## DEC-014 — Tighten M1 CORS Policy (`allow_credentials=False`) and Retain `httpx`

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Final security and validation checkpoint
- **Problem or Context:** During M1 review, two configuration items were evaluated: (1) `CORSMiddleware` had `allow_credentials=True` even though M1 sends no cookies or credentialed requests, and (2) `fastapi.testclient` emits a `StarletteDeprecationWarning` preferring `httpx2` over `httpx`.
- **Options Considered:**
  1. Leave `allow_credentials=True` and install `httpx2` to silence the warning.
  2. Set `allow_credentials=False` (keeping explicit `BACKEND_CORS_ORIGINS=["http://localhost:5173"]` and wildcard `*` rejection as defense-in-depth), and keep `httpx` without installing `httpx2`.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Follows least privilege by disabling credentialed CORS until authentication actually exists. Avoids adding an unnecessary `httpx2` dependency merely to suppress a warning, since `httpx` works cleanly and is our planned HTTP client for PyPI/OSV/GitHub calls in M3–M5.
- **Alternatives Rejected and Why:**
  - *Keeping `allow_credentials=True`:* Expands cross-origin trust surface without any M1 need.
  - *Installing `httpx2`:* Extra dependency churn with zero functional gain in M1.
- **Trade-offs and Limitations:** If authentication cookies are introduced after V1, CORS credentials and allowed origins must be explicitly re-evaluated. The Starlette warning remains visible during `pytest` runs.
- **Validation Performed:** Verified via `pytest -v` (9 passed, asserting `access-control-allow-credentials` is absent) and live `curl -i` against `http://127.0.0.1:8000/api/health` with `Origin: http://localhost:5173`.
- **Status:** Final (for V1)

---

## DEC-015 — Defer Major `vitest` Upgrade Pending Approval (Dev-Only Audit Findings)

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Final security and validation checkpoint
- **Problem or Context:** `npm audit` reported 3 vulnerabilities (1 moderate, 2 critical) rooted in `vitest@3.2.7` (`@vitest/mocker@3.2.7` and `tinypool@1.1.1`). The only automated fix requires a breaking SemVer major upgrade (`vitest@5.1.2`). `npm audit --omit=dev` reported **0 vulnerabilities**.
- **Options Considered:**
  1. Run `npm audit fix --force` immediately to bump `vitest` across two major versions (`3.x` → `5.x`).
  2. Hold off on the breaking major upgrade, document exact advisories, exposure, and mitigations, and request explicit approval before changing major versions.
- **Final Decision:** Option 2 (deferred pending user approval).
- **Why the Decision Was Selected:** Production dependencies (`react`, `react-dom`, `lucide-react`) have zero vulnerabilities, and all 3 findings affect local dev/test tooling executing only trusted repository test files. Avoids unreviewed breaking changes in Vitest 4/5 configuration or APIs during the M1 checkpoint.
- **Alternatives Rejected and Why:**
  - *`npm audit fix --force`:* Risks breaking test tooling unexpectedly and bypasses deliberate review of major-version changes.
- **Trade-offs and Limitations:** `npm audit` continues to report the 3 dev-only findings until `vitest` is upgraded to `>=4.1.12` (or `5.1.2`). Mitigated by never running Vitest as a network-exposed server or against untrusted test inputs/worker options.
- **Validation Performed:** Verified via `npm audit --json`, `npm audit --omit=dev --json`, and `npm explain` for `@vitest/mocker`, `tinypool`, and `vitest`.
- **Status:** Superseded by DEC-016


---

## DEC-016 — Controlled Upgrade of Vitest from `3.2.7` to `4.1.12` (Zero Known Vulnerabilities)

- **Date:** 2026-12-19
- **Development Milestone:** M1 — Dependency remediation and final Git checkpoint
- **Problem or Context:** Following `DEC-015`, the user approved a controlled major-version upgrade of `vitest` to remediate the 3 dev-only vulnerabilities (`tinypool@1.1.1` critical, `@vitest/mocker@3.2.7` moderate, `vitest@3.2.7` rollup critical) without blindly jumping to `vitest@5.1.2` via `npm audit fix --force`.
- **Options Considered:**
  1. Keep `vitest@3.2.7` and accept dev-only advisories.
  2. Run `npm audit fix --force` to jump two major versions to `vitest@5.1.2`.
  3. Upgrade **only** `vitest` to `^4.1.12` (smallest supported major version that patches all advisories and removes `tinypool`).
- **Final Decision:** Option 3 — upgraded `vitest` from `3.2.7` (`^3.1.4`) to **`4.1.12` (`^4.1.12`)** and updated `frontend/package-lock.json`. No other application or dev dependencies were manually changed.
- **Why the Decision Was Selected:**
  - **Security:** Vitest 4 removed the `tinypool` dependency completely and ships `@vitest/mocker@4.1.12`, resolving all 3 reported advisories (`GHSA-5gmw-xhrv-c9v3`, `GHSA-85c8-ppgw-ccpr`, `GHSA-82fw-gwwq-j7x9`, `GHSA-qxg6-89mg-rqv8`).
  - **Minimal upgrade footprint:** 1 major version (`3.x → 4.x`) instead of 2 (`3.x → 5.x`), shrinking the install tree (`added 3, removed 10`).
  - **Compatibility verified from registry metadata & Vitest 4 migration guide:**
    - Node.js `v24.13.0` satisfies `engines.node: "^20.0.0 || ^22.0.0 || >=24.0.0"`.
    - Vite `6.4.6` satisfies `vite: "^6.0.0 || ^7.0.0 || ^8.0.0"`.
    - `jsdom@26.1.0`, React Testing Library `16.3.0`, `@testing-library/jest-dom@6.6.3`, and TypeScript `~5.8.3` remain fully compatible.
    - Reviewed Vitest 4 breaking changes (Browser Mode provider packages, `workspace` → `projects`, benchmark API, UI token auth, removed subpath entrypoints, 1-based worker IDs, `resolveConfig`) — none affect UPkeep's test setup or assertions.
- **Alternatives Rejected and Why:**
  - *Staying on `3.2.7`:* Leaves avoidable critical/moderate advisories in `npm audit`.
  - *Jumping to `vitest@5.1.2`:* Larger, unnecessary 2-major jump with stricter peer requirements (`vite ^6.4.0 || ^7 || ^8`, `node ^22.12 || ^24 || >=26`).
- **Migration Changes:** Updated `vitest` version range in `frontend/package.json` (`^3.1.4` → `^4.1.12`) and regenerated `frontend/package-lock.json`. Zero changes required to `vite.config.ts`, `tsconfig.app.json`, `src/test/setup.ts`, or test files; all assertions preserved unchanged.
- **Trade-offs and Limitations:** Moves `vitest` to major version `4.x` (`5.x` is already available as `latest`, which can be evaluated later if needed). The existing `StarletteDeprecationWarning` (`httpx` vs `httpx2`) on the backend remains intentionally unchanged per `DEC-014`.
- **Validation Performed:**
  - `npm ls vitest @vitest/mocker tinypool` confirmed `vitest@4.1.12` → `@vitest/mocker@4.1.12` and `tinypool` completely removed.
  - `npm ci` exited `0` (`added 169 packages, audited 176 packages in 2s`, `found 0 vulnerabilities`).
  - `npm audit` and `npm audit --omit=dev` both exited `0` (`found 0 vulnerabilities`).
  - `vitest run` (`4.1.12`): `Test Files 2 passed (2)`, `Tests 8 passed (8)` in `504ms`.
  - `pytest -v`: `9 passed, 1 warning in 0.03s`.
  - `npm run typecheck` (`tsc -b --noEmit`) & `npm run build`: exit `0` (`732ms`).
  - Live 3-phase browser verification (`Connected` `09:41:45` → `Disconnected` with stale data cleared → `Connected` restored `09:42:38`), `0` console/CORS errors.
- **Status:** Final (supersedes `DEC-015`)
