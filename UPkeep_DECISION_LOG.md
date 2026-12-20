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


---

## DEC-017 — Native Local PostgreSQL 18 for Development/Testing and Google Cloud SQL for Production

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Database foundation (architecture decision update)
- **Problem or Context:** PostgreSQL 18.4 is already installed natively on the developer's MacBook Air M4. UPkeep is maintained by a single developer, must eventually deploy to Google Cloud, must remain available for at least 14 days during assessment, and should avoid unnecessary development infrastructure overhead or premature cloud costs. This decision supersedes the earlier M0 choice to use Supabase PostgreSQL.
- **Options Considered:**
  1. **Supabase PostgreSQL** (managed third-party database during dev).
  2. **Native local PostgreSQL 18** (`upkeep_dev` and `upkeep_test` with dedicated least-privilege roles).
  3. **Dockerized local PostgreSQL** (Docker Compose on the MacBook).
  4. **Immediate Google Cloud SQL provisioning** (use cloud database from M2 onward).
- **Final Decision:** Option 2 for development and local integration testing, paired with disposable PostgreSQL service containers for future CI (GitHub Actions) and managed **Google Cloud SQL for PostgreSQL 18** (with Dockerized FastAPI on Cloud Run) for future production deployment.
- **Why the Decision Was Selected:**
  - Reuses the existing native PostgreSQL 18.4 installation with zero extra RAM/CPU overhead.
  - Avoids vendor lock-in (no Supabase SDK, Auth, or Data APIs).
  - Avoids consuming Google Cloud trial credits or creating billable resources prematurely.
  - Preserves 100% PostgreSQL 18 SQL/JSONB/migration compatibility across local dev, CI, and Cloud SQL production.
  - Uses standard SQLAlchemy 2.x + Psycopg 3 + Alembic without Cloud SQL-specific connectors or local Docker dependencies.
- **Alternatives Rejected and Why:**
  - *Supabase PostgreSQL:* Adds external network latency, pauses/quotas, and unnecessary vendor surface when PostgreSQL 18 is already installed locally.
  - *Dockerized local PostgreSQL:* Useful for multi-developer reproducibility, but adds unnecessary container overhead on a single developer's MacBook when native PG 18 already exists.
  - *Immediate Cloud SQL provisioning:* Incurs unnecessary billing and operational setup before application features are ready.
- **Trade-offs and Limitations:**
  - Native PostgreSQL requires documented local service startup and role/database creation steps so another developer can reproduce the environment.
  - Local and production connection mechanisms differ (TCP `localhost:5432` locally vs supported secure Cloud SQL connection mechanism + Secret Manager in Cloud Run).
  - Cloud SQL introduces future operational costs and connection-pool limits across Cloud Run replicas (addressed via `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, and controlled Alembic migration runs outside replica startup).
- **Validation Performed:** Local PostgreSQL 18.4 installation and readiness verified (`localhost:5432 - accepting connections`); `sqlalchemy-2.1.10`, `psycopg-3.3.10`, and `alembic-1.20.1` installed; unit tests (`14 passed`) and offline Alembic SQL compilation verified. Live connection tests currently blocked on local password authentication mismatch for `upkeep_dev_user` and `upkeep_test_user`.
- **Status:** Final (supersedes Supabase PostgreSQL references in M0 docs)

---

## DEC-018 — Eight-Table Relational Schema with `organizations` and `teams` Composite Tenant Boundary

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Database foundation
- **Problem or Context:** Dependencies must belong to clean, enforceable tenant ownership boundaries without introducing authentication, user management, or RBAC UI in V1. The initial M2 checkpoint proposed a 6-table schema with a free-form `tenant_id` string; the revised approved design replaces free-form `tenant_id` with normalized `organizations` and `teams` tables.
- **Options Considered:**
  1. 6-table schema with a free-form `tenant_id` string column on `dependencies`.
  2. Full multi-tenant schema including `users`, `memberships`, and `roles` in M2.
  3. **8-table schema:** `organizations`, `teams`, `dependencies`, `scan_runs`, `raw_api_responses`, `package_metadata`, `vulnerabilities`, and `repository_health` — with a composite FK `dependencies(organization_id, team_id) -> teams(organization_id, id)`.
- **Final Decision:** Option 3. Implemented in SQLAlchemy 2.x models and Alembic migration `0001_initial_schema` in `database/migrations/versions/`.
- **Why the Decision Was Selected:**
  - Enforces **database-level** tenant integrity: the composite foreign key makes it impossible for a dependency to reference a team belonging to a different organization.
  - Allows different teams/organizations to monitor the same `(ecosystem, package_name, installed_version)` independently while preventing duplicates within the same team.
  - Keeps raw provider payloads (`raw_api_responses`, enforcing `success=TRUE -> response_json IS NOT NULL`) strictly separated from normalized tables (`package_metadata`, `vulnerabilities`, `repository_health`).
  - Avoids premature `users`, auth, or RBAC tables that are out of scope for V1.
  - Uses standard PostgreSQL 18 types only (`UUID` with built-in `gen_random_uuid()`, `TIMESTAMPTZ`, `JSONB`, `CHECK` constraints) — zero PostgreSQL extensions required.
- **Alternatives Rejected and Why:**
  - *Free-form `tenant_id`:* Weak referential integrity and requires a larger future data migration when organizations/teams are introduced.
  - *Full auth/RBAC tables now:* Violates V1 scope restrictions.
- **Trade-offs and Limitations:** Repositories and future API routes must supply or resolve both `organization_id` and `team_id` when scoping dependencies (using a default local org/team seed in V1 until auth exists). No `Base.metadata.create_all()` is allowed on startup; schema changes run exclusively through Alembic.
- **Validation Performed:** Offline Alembic PostgreSQL DDL verified (`OFFLINE_SQL_OK`); `alembic downgrade base && alembic upgrade head && alembic check` passed with zero drift on `upkeep_dev`; 14 backend unit tests passed; 9 live PostgreSQL 18 integration tests (`tests/test_database_integration.py`) passed against `upkeep_test`.
- **Status:** Final


---

## DEC-019 — Enforce `JSONB(none_as_null=True)` and `jsonb_typeof` on `raw_api_responses`

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Database foundation (live integration test fix)
- **Problem or Context:** When `tests/test_database_integration.py::test_check_constraints_reject_invalid_rows` ran against real PostgreSQL 18.4, inserting `RawApiResponse(success=True, response_json=None)` unexpectedly **succeeded** instead of failing the `success_requires_payload` CHECK constraint. SQLAlchemy's default `JSONB` column persists Python `None` as JSON literal `'null'::jsonb`, which satisfies SQL `IS NOT NULL`.
- **Options Considered:**
  1. Rely only on application-layer validation before inserting rows.
  2. Configure `JSONB(none_as_null=True)` in `RawApiResponse` AND tighten the PostgreSQL CHECK constraint to `(success = TRUE AND response_json IS NOT NULL AND jsonb_typeof(response_json) IN ('object', 'array')) OR (success = FALSE)`.
- **Final Decision:** Option 2. Updated `backend/app/models/raw_api_response.py` and `database/migrations/versions/0001_initial_schema.py`, then cleanly downgraded/upgraded both `upkeep_dev` and `upkeep_test`. Also added `path_separator = os` in `backend/alembic.ini` to remove Alembic 1.20's deprecation warning.
- **Why the Decision Was Selected:** Fixes the subtle Python `None` vs JSON `'null'` mismatch at both ORM and database constraint levels so even raw SQL cannot record a "successful" external API call without a real JSON object or array payload. Proves the value of testing against real PostgreSQL rather than SQLite.
- **Alternatives Rejected and Why:**
  - *App-only validation:* Does not protect against direct SQL inserts or future callers bypassing the helper.
- **Trade-offs and Limitations:** Requires raw provider responses to be JSON objects or arrays (which matches PyPI, OSV.dev, and GitHub REST API contracts).
- **Validation Performed:** `alembic downgrade base && alembic upgrade head && alembic check` reported `No new upgrade operations detected.` with zero Alembic warnings; `pytest -m integration -v` passed **9/9** (including the previously failing CHECK constraint test).
- **Status:** Final


---

## DEC-020 — Canonical PyPI Package Name & PEP 440 Version Identity

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Final completion and architecture corrections
- **Problem or Context:** Storing raw user-submitted package names and versions caused equivalent identifiers (e.g., `My_Package`, `my-package`, `my.package`, `1.0`, `1.0.0`) to create duplicate dependency rows within the same team.
- **Options Considered:**
  1. Simple `.lower()` string matching.
  2. Strict PEP 508 name validation + `packaging.utils.canonicalize_name` + `packaging.version.Version` + `packaging.utils.canonicalize_version(..., strip_trailing_zero=True)`, storing **both** original submitted strings (`package_name`, `installed_version`) and canonical identities (`normalized_package_name`, `canonical_version`).
- **Final Decision:** Option 2. Added `packaging>=24.0,<27.0` explicitly to `backend/requirements.txt` and enforced `UNIQUE(team_id, ecosystem, normalized_package_name, canonical_version)` at the PostgreSQL level.
- **Why the Decision Was Selected:** Matches official Python packaging standards, rejects invalid/traversal inputs (`../evil`, spaces, non-PEP 440 strings) before storage or future URL construction, preserves original user input for display, and prevents silent duplicates across equivalent names/versions.
- **Alternatives Rejected and Why:**
  - *`.lower()` only:* Misses `_`/`.`/`-` equivalence and `1.0` vs `1.0.0` equivalence.
  - *`canonicalize_name()` alone:* Does not reject spaces, slashes, or invalid characters.
- **Trade-offs and Limitations:** Canonicalization strips trailing zeros (`9.0.0` → `9`, `1.0.0` → `1`), so UI/API always returns `installed_version` alongside `canonical_version`. Does not yet verify package existence on PyPI (begins in M3).
- **Validation Performed:** 28 parametrized unit tests in `tests/test_dependency_service.py`, DB uniqueness tests in `tests/test_database_integration.py`, and live HTTP `201`/`409`/`422` verification.
- **Status:** Final

---

## DEC-021 — Historical Security Data Protection (`ON DELETE RESTRICT`) & Scan-Scoped Provider Ownership

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Final completion and architecture corrections
- **Problem or Context:** The initial `0001_initial_schema` used `ON DELETE CASCADE` / `SET NULL` and duplicated `dependency_id` on all four provider tables with nullable `scan_run_id`. Deleting a dependency could silently erase historical vulnerability records, and redundant `dependency_id` risked inconsistent ownership against `scan_runs.dependency_id`.
- **Options Considered:**
  1. Keep `CASCADE` deletes and redundant `dependency_id`.
  2. Switch **all** 7 foreign keys and ORM relationships to `ON DELETE RESTRICT` (`passive_deletes=True`, no `delete-orphan`), remove redundant `dependency_id` from all 4 provider tables, make `scan_run_id NOT NULL` on all 4 provider tables, and enforce per-scan uniqueness (`UNIQUE(scan_run_id)` on `package_metadata` & `repository_health`, `UNIQUE(scan_run_id, advisory_id)` on `vulnerabilities`).
- **Final Decision:** Option 2. Implemented in migration `0002_dep_identity_history`.
- **Why the Decision Was Selected:** Guarantees historical security records cannot be accidentally wiped via parent deletion, eliminates contradictory ownership paths (strict chain: `provider record → scan_run → dependency → team → organization`), and prevents duplicate snapshots or advisories within one scan.
- **Alternatives Rejected and Why:**
  - *`CASCADE` deletes:* Destroys audit/security history unexpectedly.
  - *Redundant `dependency_id`:* Introduces denormalized inconsistency risk without demonstrated query need.
- **Trade-offs and Limitations:** Future dependency removal will require explicit **soft deletion / archival** (e.g., `archived_at TIMESTAMPTZ`) rather than hard deletes. Raw provider records are protected from cascading deletion, **not** yet write-once/immutable at the PostgreSQL trigger/role level (do not claim immutability until enforced).
- **Validation Performed:** Verified via live `pg_constraint` inspection (all 7 FKs `ON DELETE RESTRICT`), `test_historical_data_protection_restricts_deletes`, `test_provider_uniqueness_and_check_constraints`, and `test_postgres_connectivity_and_schema_tables`.
- **Status:** Final

---

## DEC-022 — Direct `organization_id` + Composite Foreign Key on `dependencies`

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Final completion and architecture corrections
- **Problem or Context:** Evaluated whether `dependencies` should store only `team_id` (deriving `organization_id` via `teams`) or retain both `organization_id` and `team_id` with a composite foreign key.
- **Options Considered:**
  1. Team-only ownership (`dependencies.team_id -> teams.id`).
  2. Retain `organization_id` directly on `dependencies` with composite FK `(organization_id, team_id) -> teams(organization_id, id)`.
- **Final Decision:** Option 2 (retained from `DEC-018`, with `ON DELETE RESTRICT`).
- **Why the Decision Was Selected:** Enables fast organization-wide queries (future org dashboards, usage summaries, and RLS/filtering) without joining `teams`, while the composite FK backed by `UNIQUE(organization_id, id)` on `teams` prevents any cross-organization team mismatch at the database level.
- **Alternatives Rejected and Why:**
  - *Team-only:* Requires an extra join for every org-scoped query and makes future org-level partitioning/RLS slightly harder.
- **Trade-offs and Limitations:** Costs one extra indexed UUID column per dependency row (`organization_id`). **Important:** Relational constraints ensure structural integrity only — they do **not** replace authentication, membership checks, or RBAC (planned after V1).
- **Validation Performed:** Verified by `test_composite_fk_blocks_cross_organization_team_reference`.
- **Status:** Final

---

## DEC-023 — Strict Test Database Safety Guard & Runtime Connection Verification

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Final completion and architecture corrections
- **Problem or Context:** Checking only `db_name.endswith("_test")` is insufficient to guard against accidentally running destructive Alembic downgrades or test cleanups against an unintended database, host, port, or superuser role.
- **Options Considered:**
  1. Suffix check (`*_test`).
  2. Strict parsed-target guard requiring explicit `TEST_DATABASE_URL`, local host (`localhost`/`127.0.0.1`/`::1`), port `5432`, exact DB name `upkeep_test`, exact role `upkeep_test_user`, distinct canonical target from `DATABASE_URL`, **plus** runtime `SELECT current_database(), current_user` verification (`verify_connected_test_database`) before destructive operations.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Eliminates accidental targeting of `upkeep_dev`, unrelated `*_test` DBs, remote DBs, or superuser roles.
- **Alternatives Rejected and Why:**
  - *Suffix-only check:* Too permissive; could match an unrelated or remote database ending in `_test`.
- **Trade-offs and Limitations:** Future GitHub Actions CI will require an explicit, narrowly scoped CI configuration path (e.g., dedicated CI flag verifying ephemeral runner DB) without weakening local defaults.
- **Validation Performed:** 9 unit tests in `tests/test_config.py` covering missing URL, dev DB, unexpected `*_test`, host, port, role, matching target, and mismatched runtime identity.
- **Status:** Final

---

## DEC-024 — Incremental Alembic Migration Discipline & SQLAlchemy 2.x `autobegin` Fix

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Final completion and architecture corrections
- **Problem or Context:** `0001_initial_schema` had already been applied to `upkeep_dev`. Rewriting `0001` or downgrading `upkeep_dev` violates production migration discipline. Additionally, running `0002` exposed two real-world lessons: (1) Alembic's `alembic_version.version_num` defaults to `VARCHAR(32)` (requiring short revision ID `0002_dep_identity_history`), and (2) calling `connection.execute()` inside `env.py` on the same connection used by `context.begin_transaction()` triggers SQLAlchemy 2.x `autobegin`, silently rolling back Alembic's migration when the connection closes.
- **Options Considered:**
  1. Edit `0001_initial_schema.py` in place and downgrade `upkeep_dev`.
  2. Preserve `0001_initial_schema.py` untouched, add incremental migration `0002_dep_identity_history` (`0002_dependency_identity_and_history_constraints.py`) with preflight checks (no silent deletion of conflicts/orphans), review offline SQL before applying, run `upgrade head` only on `upkeep_dev`, and run `verify_connected_test_database` on a **separate** read-only connection in `env.py`.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Matches real production migration practice and fixes a subtle SQLAlchemy 2.x transaction-wrapping bug. Also records the earlier M2 `upkeep_dev` downgrade/re-upgrade (done prior to this policy) as a lesson: future dev/prod DBs must only move forward via incremental migrations.
- **Alternatives Rejected and Why:**
  - *Rewriting applied migrations:* Breaks migration history integrity across environments.
- **Trade-offs and Limitations:** Requires adding new migration files for schema changes rather than editing prior ones.
- **Validation Performed:** Offline SQL reviewed prior to execution; `alembic upgrade head`, `current`, and `check` reported `0002_dep_identity_history (head)` and `No new upgrade operations detected.` on both `upkeep_dev` and `upkeep_test`. Destructive `0002 -> 0001 -> 0002` executed exclusively on verified `upkeep_test`.
- **Status:** Final

---

## DEC-025 — Separate Liveness (`GET /api/health`) and Readiness (`GET /api/health/ready`)

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Final completion and architecture corrections
- **Problem or Context:** Container orchestrators (like future Cloud Run) need to distinguish "is the FastAPI process alive?" from "can it currently reach PostgreSQL?" without restarting healthy processes during transient DB blips or leaking DB internals on failure.
- **Options Considered:**
  1. Check PostgreSQL inside `GET /api/health`.
  2. Keep `GET /api/health` database-independent (liveness) and add `GET /api/health/ready` executing `SELECT 1` with bounded connection/pool timeouts, returning `200` `{"status":"ready","database":"connected"}` or `503` `{"status":"not_ready","database":"unavailable"}`.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Prevents cascading restarts on DB outages, avoids leaking credentials/SQL errors/tracebacks, and aligns with Cloud Run startup/readiness probe best practices.
- **Alternatives Rejected and Why:**
  - *Combined check:* Conflates process crashes with database unavailability and breaks M1 liveness semantics.
- **Trade-offs and Limitations:** `SELECT 1` verifies connectivity only (not schema revision or write capacity).
- **Validation Performed:** Tested via `test_liveness_stays_200_even_when_readiness_fails`, `test_readiness_returns_200_against_real_postgres`, and live isolated FastAPI instance on port `8001` with unreachable DB (liveness `200`, readiness `503` with safe JSON) vs port `8000` (readiness `200`).
- **Status:** Final

---

## DEC-026 — Controlled Dev Workspace & Dependency Registration/Retrieval APIs

- **Date:** 2026-12-19
- **Development Milestone:** M2 — Final completion and architecture corrections
- **Problem or Context:** V1 needs working `POST /api/dependencies`, `GET /api/dependencies`, and `GET /api/dependencies/{dependency_id}` endpoints before authentication/RBAC exist, without accepting untrusted `organization_id`/`team_id` overrides or risking accidental exposure in production.
- **Options Considered:**
  1. Accept `organization_id`/`team_id` in the request body.
  2. Use a hardcoded global default tenant active in all environments.
  3. Resolve a configured dev/test org+team (`DEV_WORKSPACE_ORG_SLUG`/`DEV_WORKSPACE_TEAM_SLUG`), **fail closed (`403`)** whenever `APP_ENV` is not `development` or `test`, return `503` if unseeded, forbid extra request fields (`extra="forbid"`), rely on PostgreSQL `UNIQUE` (`IntegrityError` → `409`) for race-safe deduplication, and bound pagination (`limit` 1..100, `offset` >= 0) with deterministic ordering.
- **Final Decision:** Option 3. Cleanly layered across `schemas/dependency.py`, `services/dependency_service.py`, `repositories/dependency_repository.py`, and `api/routes/dependencies.py`.
- **Why the Decision Was Selected:** Prevents privilege/tenant spoofing, fails closed outside local dev/test, handles concurrent duplicate registrations safely via DB constraints, and avoids update/delete/scan scope creep in M2.
- **Alternatives Rejected and Why:**
  - *Caller-supplied tenant IDs:* Unsafe even in development prototypes.
  - *Global default tenant active in production:* Risks unauthenticated production data exposure.
- **Trade-offs and Limitations:** This is strictly a **temporary V1 development mechanism** — NOT production authentication or tenant isolation.
- **Validation Performed:** 7 API integration tests (`tests/test_api_integration.py`) + all 15 live HTTP verification scenarios against `upkeep_dev` including restart persistence.
- **Status:** Final


---

## DEC-027 — Isolated Provider Clients with Bounded `httpx`, Retries, and SSRF Protections

- **Date:** 2026-12-19
- **Development Milestone:** M3–M6 — Dependency intelligence and scan orchestration
- **Problem or Context:** UPkeep integrates three independent external APIs (`PyPI`, `OSV.dev`, `GitHub`) whose availability, rate limits, response sizes, and metadata trustworthiness vary. Untrusted PyPI URLs must never become SSRF vectors.
- **Options Considered:**
  1. Direct inline `requests.get()` calls inside route handlers.
  2. Isolated provider modules (`base.py`, `pypi_provider.py`, `osv_provider.py`, `github_provider.py`) sharing a bounded `httpx.Client` (`timeout`, `follow_redirects=False`, streaming `max_response_bytes`, bounded exponential retries on `TimeoutException`/`ConnectError`/`429`/`502`/`503`/`504`, `sanitize_error_message` token redaction).
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Keeps provider logic testable offline via `httpx.MockTransport`, prevents memory exhaustion from oversized payloads, avoids leaking `GITHUB_TOKEN` in errors/raw JSON, and eliminates redirect/SSRF risks by disabling redirects and calling only fixed hosts (`pypi.org`, `api.osv.dev`, `api.github.com`).
- **Alternatives Rejected and Why:**
  - *Following redirects or arbitrary PyPI URLs:* Enables SSRF and untrusted host hopping.
  - *Retrying `404`/`403` rate limits:* Wastes quota and slows scan responses.
- **Trade-offs and Limitations:** If an upstream legitimately moves a package behind a `301`/`302` redirect, UPkeep reports `invalid_response` rather than following redirects (explicit security trade-off).
- **Validation Performed:** 23 provider unit tests in `tests/test_providers.py` (including redirects, size limits, rate limits, invalid/unsafe GitHub URLs, and token redaction) + live PyPI/OSV/GitHub scans.
- **Status:** Final

---

## DEC-028 — Honest OSV Severity Extraction (Preserve Unknown as `NULL`)

- **Date:** 2026-12-19
- **Development Milestone:** M3–M6 — Dependency intelligence and scan orchestration
- **Problem or Context:** OSV.dev advisories inconsistently populate severity fields; some carry `database_specific.severity` strings, some carry raw CVSS vectors, and many omit severity entirely.
- **Options Considered:**
  1. Compute/invent heuristic severity labels from CVSS vectors or default missing values to `MEDIUM`.
  2. Extract only explicit `database_specific.severity` strings (uppercased) and store `NULL` whenever absent.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Guarantees zero fabricated security ratings and faithfully represents upstream advisory metadata.
- **Alternatives Rejected and Why:**
  - *Inventing defaults:* Misleading and unsafe for security prioritization.
- **Trade-offs and Limitations:** Advisories with only a CVSS vector display `NULL` severity until a documented CVSS parser is explicitly approved in a future version. In live verification (`pillow 9.0.0` + `requests 2.19.0`), **41 of 98 real advisories** had `NULL` severity (`HIGH`: 34, `MODERATE`: 17, `CRITICAL`: 6).
- **Validation Performed:** Unit tested in `test_osv_fetch_with_vulnerabilities_preserves_unknown_severity_and_dedupes` and observed live against OSV.dev.
- **Status:** Final

---

## DEC-029 — Strict GitHub Repository URL Validation & Fixed API Host

- **Date:** 2026-12-19
- **Development Milestone:** M3–M6 — Dependency intelligence and scan orchestration
- **Problem or Context:** PyPI `project_urls` and `home_page` are user-controlled package metadata that can point to non-GitHub hosts, sponsor links, malformed URLs, or malicious hosts.
- **Options Considered:**
  1. Regex substring search for `github.com/` and fetch the URL directly.
  2. Parse with `urlsplit`, restrict to `http`/`https`, hostname in `{github.com, www.github.com}`, forbid userinfo and custom ports, block traversal/reserved GitHub paths, validate `owner`/`repo` against `^[A-Za-z0-9_.-]+$`, strip `.git`, and always request fixed `https://api.github.com/repos/{owner}/{repo}`.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Eliminates SSRF, enforces canonical GitHub repository discovery, and cleanly treats packages without a valid GitHub repo as `not_applicable` rather than a failure or proof of abandonment.
- **Alternatives Rejected and Why:**
  - *Substring search:* Bypassable by `https://github.com@evil.example/a/b`.
- **Trade-offs and Limitations:** Repositories hosted on GitLab/Bitbucket/Codeberg report `not_applicable` (`repository_maintenance = "unknown"`) in V1.
- **Validation Performed:** 10 parametrized test cases in `test_parse_github_owner_repo_validates_strictly` + `test_github_fetch_invalid_url_returns_not_applicable_without_http_call`.
- **Status:** Final

---

## DEC-030 — Synchronous Threadpool Orchestration with Short Two-Phase Transactions & DB Scan Lock

- **Date:** 2026-12-19
- **Development Milestone:** M3–M6 — Dependency intelligence and scan orchestration
- **Problem or Context:** Scan orchestration combines PostgreSQL writes with 3 external HTTP calls and must neither block FastAPI's event loop, hold DB connections open during network I/O, leave scans stuck `running`, nor permit overlapping scans for the same dependency.
- **Options Considered:**
  1. Introduce Celery/Redis background job queue.
  2. Hold a single DB transaction open across all HTTP calls inside an `async def` route.
  3. Synchronous `def` route (runs in Starlette's worker threadpool automatically) using **two short DB transactions** around the HTTP phase: `TX 1` inserts `scan_run(status='running')` guarded by PostgreSQL partial unique index `uq_scan_runs_one_active_per_dependency` (`status IN ('pending', 'running')`), HTTP phase runs with zero open DB transaction, `TX 2` persists raw + normalized records + finalized status, plus a fallback `try/except` marking `failed` on unexpected errors.
- **Final Decision:** Option 3. Added via incremental migration `0003_scan_lock_and_archived` (along with nullable `repository_health.archived`).
- **Why the Decision Was Selected:** Fits V1's single-developer architecture (no Redis/Celery), never blocks the event loop, never exhausts DB connection pools during slow external API calls, and guarantees DB-safe concurrency control across workers.
- **Alternatives Rejected and Why:**
  - *Celery/Redis:* Explicit V1 non-goal.
  - *Long-lived DB transaction during HTTP:* Starves Cloud SQL connection pools under slow upstream responses.
- **Trade-offs and Limitations:** `POST /scans` waits for the 3 providers (observed ~2–3s per live scan); future scheduled/bulk scans can reuse `execute_dependency_scan()` inside a worker or Cloud Scheduler target.
- **Validation Performed:** `test_overlapping_scan_is_blocked_by_partial_unique_index`, complete/partial/failed scan integration tests, `alembic check` zero drift on `upkeep_dev` and `upkeep_test`, and 4 live scans.
- **Status:** Final

---

## DEC-031 — Explainable Dimension-Level Health Indicators (No Arbitrary Score)

- **Date:** 2026-12-19
- **Development Milestone:** M3–M6 — Dependency intelligence and scan orchestration
- **Problem or Context:** Health assessments must clearly communicate security, freshness, and maintenance without hiding unknown results or inventing an arbitrary weighted score.
- **Options Considered:**
  1. Single opaque 0–100 weighted numeric score.
  2. Three explicit dimensions (`security`, `version_freshness` via PEP 440, `repository_maintenance` with configurable `REPO_INACTIVITY_THRESHOLD_DAYS=365`) plus a transparent heuristic `overall_indicator` (`needs_attention` > `incomplete_assessment` > `monitor` > `healthy`).
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Directly honors partial-failure honesty (failed OSV yields `security="unknown"`, `vulnerability_count=None`, `overall_indicator="incomplete_assessment"` — never `0` vulnerabilities!), prevents string-comparison bugs (`9.0.0` < `10.0.0`), and ensures vulnerabilities always override healthy freshness/maintenance.
- **Alternatives Rejected and Why:**
  - *Opaque numeric score:* Masks missing provider data behind misleading averages.
- **Trade-offs and Limitations:** The `365`-day inactivity threshold is a configurable heuristic, not proof that a stable library is abandoned or insecure.
- **Validation Performed:** Unit tests in `tests/test_health_evaluator.py` + live scan evaluations for `pillow 9.0.0`, `requests 2.19.0`, `httpx 0.28.1`, and nonexistent package.
- **Status:** Final

---

## DEC-032 — Sanitized Scan API Responses & Route Ordering (`/latest` Before `/{scan_id}`)

- **Date:** 2026-12-19
- **Development Milestone:** M3–M6 — Dependency intelligence and scan orchestration
- **Problem or Context:** Scan endpoints must serve everything the upcoming M7 frontend needs without exposing raw multi-megabyte provider JSON blobs, tokens, or cross-workspace data.
- **Options Considered:**
  1. Include full `raw_api_responses.response_json` in every scan API response.
  2. Return structured `ScanDetailResponse` containing sanitized `provider_statuses`, normalized `metadata`, `vulnerabilities`, `repository_health` (including `archived`), and `health_indicators`, while keeping raw JSONB strictly in PostgreSQL. Register `/latest` **before** `/{scan_id}`.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Protects payload size and internal provider fields, ensures `"latest"` is never misinterpreted as a UUID (`422`), and keeps every endpoint scoped to the controlled dev workspace (`404` for other workspaces, `403` outside `development`/`test`).
- **Alternatives Rejected and Why:**
  - *Returning raw JSONB publicly:* Bloats responses and risks exposing unexpected upstream fields.
- **Trade-offs and Limitations:** Raw JSONB debugging currently requires direct PostgreSQL inspection.
- **Validation Performed:** `test_scan_api_routes_history_latest_and_workspace_isolation` + live HTTP verification + `frontend/src/types/dependency.ts` contract types added.
- **Status:** Final


---

## DEC-033 — Frontend Routing (`react-router-dom`) and Lightweight State Management

- **Date:** 2026-12-19
- **Development Milestone:** M7 — Complete frontend integration
- **Problem or Context:** Moving from the M1 single-page foundation to 6 real routes (`Overview`, `Dependencies`, `Dependency Details`, `Security`, `Activity`, `Settings`) requires clean client-side navigation, deep-linkable URLs (including `?scan=<id>` and `?status=...`), and request cancellation without adding heavy state frameworks.
- **Options Considered:**
  1. Manual hash/state switching inside `App.tsx`.
  2. `react-router-dom` (`^7.6.0`) + small custom `useApiResource` hook (`AbortController` cancellation) and local React state.
  3. Add Redux Toolkit or TanStack Query.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** `react-router-dom` adds only 4 packages with **`0` npm audit vulnerabilities**, enables shareable filtered URLs and clean historical scan deep links, and pairs cleanly with a 50-line `useApiResource` hook that cancels stale requests automatically on unmount or dependency change.
- **Alternatives Rejected and Why:**
  - *Redux / TanStack Query:* Unnecessary dependency and conceptual overhead for V1's 6 views.
- **Trade-offs and Limitations:** Navigating between tabs triggers fresh REST fetches rather than serving cached results across pages (keeps displayed security data immediately fresh).
- **Validation Performed:** `npm audit` (0 vulnerabilities), 11 passing Vitest tests using `MemoryRouter`, and live browser navigation across all 6 routes.
- **Status:** Final

---

## DEC-034 — Batched Workspace Dashboard Endpoints (Zero N+1)

- **Date:** 2026-12-19
- **Development Milestone:** M7 — Complete frontend integration
- **Problem or Context:** Computing Overview metrics, enriched dependency list columns, latest-scan-only security findings, and scan activity from the existing per-dependency endpoints would trigger N+1 HTTP/SQL calls.
- **Options Considered:**
  1. Issue one request per dependency from the React frontend.
  2. Add minimal workspace-scoped endpoints (`GET /api/workspace/summary`, `GET /api/workspace/security`, `GET /api/workspace/activity`) and attach `latest_scan` to `GET /api/dependencies` using a single `LEFT JOIN LATERAL` + pre-aggregated `vuln_counts` CTE query (plus batch-loaded `raw_api_responses` for activity).
- **Final Decision:** Option 2 — no new database tables or migrations required.
- **Why the Decision Was Selected:** Eliminates N+1 queries, preserves backward compatibility with existing endpoints, enforces dev-workspace fail-closed `403` protection identically, and prevents double-counting vulnerabilities.
- **Alternatives Rejected and Why:**
  - *Client-side N+1:* Slow and scales poorly past a few packages.
- **Trade-offs and Limitations:** `list_enriched_workspace_dependencies` currently filters/paginates in Python after fetching the workspace's dependencies; fine for V1 workspace sizes (move filtering into SQL if workspaces grow to thousands of dependencies).
- **Validation Performed:** Verified in `backend/tests/test_workspace_api.py` (including production `403` fail-closed checks and `UNKNOWN` severity filter) and live browser rendering.
- **Status:** Final

---

## DEC-035 — Nonexistent-Package Security Semantics (PyPI Must Confirm Existence for Clean Result)

- **Date:** 2026-12-19
- **Development Milestone:** M7 — Complete frontend integration
- **Problem or Context:** During M3–M6 live verification, `upkeep-nonexistent-pkg-999999 1.0.0` returned PyPI `404` and OSV `200 {}` (empty). Reporting `security = "no_known_vulnerabilities"` (`0` vulns) for a package whose existence PyPI could not confirm is misleading.
- **Options Considered:**
  1. Treat any successful empty OSV response as `no_known_vulnerabilities`.
  2. Update `evaluate_security()` and `database/queries/dependency_summary.sql` so an empty OSV response when `pypi_succeeded=False` returns **`("unknown", None)`** (and `overall_indicator = "incomplete_assessment"`), while still surfacing real known vulnerabilities if OSV returns `> 0` advisories. Also enrich `ProviderStatusResponse.status` with `not_found` and `rate_limited` derived from persisted `status_code` / `error_message` (no DB migration required).
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Prevents false "clean" signals for misspelled or nonexistent packages while never hiding real CVEs when reported.
- **Alternatives Rejected and Why:**
  - *Trusting empty OSV blindly:* Creates silent false negatives for typosquatted or misspelled package names.
- **Trade-offs and Limitations:** OSV pagination (`next_page_token`) is not yet looped beyond the first page (OSV returns up to ~1,000 vulns per page; `pillow 9.0.0` returned 88 in one page) — noted as a known limitation.
- **Validation Performed:** Unit tests in `test_health_evaluator.py`, API integration test in `test_workspace_api.py`, updated `dependency_summary.sql` test in `test_database_integration.py`, and live browser check on `upkeep-nonexistent-pkg-999999` showing `PyPI: Not found` and `Security: Unknown`.
- **Status:** Final

---

## DEC-036 — Separate Normal vs Synchronous Scan HTTP Timeouts

- **Date:** 2026-12-19
- **Development Milestone:** M7 — Complete frontend integration
- **Problem or Context:** Normal REST reads complete in milliseconds, while `POST /api/dependencies/{id}/scans` executes up to 3 external API calls synchronously with bounded retries and backoff.
- **Options Considered:**
  1. One short global timeout (e.g., 5s) across all requests.
  2. `REQUEST_TIMEOUT_MS = 8000` for normal API calls and `SCAN_TIMEOUT_MS = 45000` specifically for `triggerDependencyScan`, with disabled duplicate-submit buttons and merged `AbortSignal` cancellation.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Prevents spurious client-side timeouts while a real scan finishes safely on the backend, and does not fabricate live step-by-step progress that the synchronous API does not stream.
- **Alternatives Rejected and Why:**
  - *Short global timeout:* Causes false failures on slow upstream calls (e.g., `pillow` took `5.1s` live).
- **Trade-offs and Limitations:** Users wait ~1.4–5.1s for the synchronous scan response with a spinner until completion.
- **Validation Performed:** Live browser scan of `click 8.1.7` (`1.6s`, `Completed`) and unit tests verifying `409`/partial/failed states.
- **Status:** Final

---

## DEC-037 — Accessible Semantic Badges & Safe External Link Handling

- **Date:** 2026-12-19
- **Development Milestone:** M7 — Complete frontend integration
- **Problem or Context:** Security tools must communicate status clearly without relying solely on color, and must safely render external URLs sourced from third-party package/advisory metadata.
- **Options Considered:**
  1. Color-only status dots and raw `<a href={url}>` links.
  2. Reusable `StatusBadge` components pairing semantic color + Lucide icon + explicit text label (`green`, `amber`, `red`, `gray`), plus `safeExternalUrl()` allowing only `http:`/`https:` schemes with `rel="noopener noreferrer"`.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Accessible for color-blind/screen-reader users and blocks `javascript:`/`data:` URL injection from upstream metadata.
- **Alternatives Rejected and Why:**
  - *Color-only indicators / unvalidated hrefs:* Poor accessibility and unnecessary XSS risk.
- **Trade-offs and Limitations:** None meaningful for V1.
- **Validation Performed:** Verified visually on desktop (`1280x800`) and mobile (`390x844`) screenshots across all 6 routes with `0` console errors.
- **Status:** Final

---

## DEC-038 — Google OAuth 2.0 / OIDC via Authlib & Opaque PostgreSQL Sessions

- **Date:** 2026-12-19
- **Development Milestone:** M8 — Authentication, membership, and RBAC
- **Problem or Context:** Replace the temporary unauthenticated dev workspace (`DEC-025`) with real Google authentication, multi-replica safe OAuth state validation, CSRF protection, and zero tokens stored in `localStorage`.
- **Options Considered:**
  1. Stateless JWT stored in `localStorage`.
  2. Authlib Google OIDC (`openid email profile`, validating `state`, `nonce`, JWKS signature, `iss`, `aud`, `exp`, `email_verified`) + opaque SHA-256-hashed PostgreSQL `sessions` table (`HttpOnly`, `SameSite=Lax`, `Secure` outside dev/test) + PostgreSQL `oauth_states` + in-memory `X-CSRF-Token` header verified with `hmac.compare_digest`.
- **Final Decision:** Option 2 (migration `0004_auth_rbac_and_settings`). Removed `DEV_WORKSPACE_*` bypass completely.
- **Why the Decision Was Selected:** Immediate server-side logout/revocation, zero XSS token theft via `localStorage`, multi-replica Cloud Run safety without sticky sessions, and stable identity keyed by `UNIQUE(auth_provider, external_subject)` (Google `sub`).
- **Alternatives Rejected and Why:**
  - *JWT in `localStorage`:* Exposed to XSS and cannot be immediately revoked.
- **Trade-offs and Limitations:** One lightweight DB lookup per authenticated API request; live Google OAuth sign-in awaits user-supplied `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`.
- **Validation Performed:** Verified in `backend/tests/test_auth_rbac.py` (unconfigured `503`, callback state replay rejection, token hashing, expiry, CSRF, logout revocation) and frontend Vitest auth tests.
- **Status:** Final

---

## DEC-039 — Organization/Team RBAC Enforcement & Composite Membership Integrity

- **Date:** 2026-12-19
- **Development Milestone:** M8 — Authentication, membership, and RBAC
- **Problem or Context:** Enforce `admin`, `manager`, and `member` permissions across organizations and teams without allowing cross-organization team assignments or privilege escalation.
- **Options Considered:**
  1. UI-only permission hiding.
  2. Database composite FKs on `team_memberships` (`(organization_id, team_id) -> teams` and `(organization_id, user_id) -> organization_memberships`, both `ON DELETE RESTRICT`) plus backend FastAPI dependencies (`get_workspace_context`, `require_roles`).
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Prevents invalid cross-org team memberships at the PostgreSQL layer, guarantees `member` read-only (`403` on mutations), confines `manager` to assigned teams, and grants `admin` full org control.
- **Alternatives Rejected and Why:**
  - *Frontend-only checks:* Trivial to bypass via direct REST calls.
- **Trade-offs and Limitations:** Assigning a member requires them to sign in once with Google first so their verified `sub` exists (no unverified pre-provisioning or email-domain auto-join).
- **Validation Performed:** `test_rbac_admin_manager_member_and_cross_team_isolation` and `test_onboarding_creates_org_and_admin_membership` on real PostgreSQL 18.
- **Status:** Final

---

## DEC-040 — Bounded OSV Pagination, Stale Scan Recovery & Protected Internal Scheduler

- **Date:** 2026-12-19
- **Development Milestone:** M9 — Automation, reliability, and logging
- **Problem or Context:** Complete automated scanning, orphaned `running` scan recovery, and OSV `next_page_token` pagination without adding Celery/Redis/Kafka.
- **Options Considered:**
  1. Introduce Celery + Redis worker fleet.
  2. Reusable `scheduler_service.run_scheduled_scans()` + atomic `recover_stale_scans()` (`UPDATE ... WHERE status IN ('pending','running') AND started_at < cutoff`) + local CLI (`python -m app.cli_scan`) + protected internal endpoint (`POST /api/internal/scans/run`, `X-Scheduler-Secret` fails closed `503`/`403`) + bounded `MAX_OSV_PAGES=5` loop failing closed on overflow.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Single-developer maintainable, Cloud Scheduler ready, respects per-org `scan_interval_hours`, and never silently truncates vulnerability counts or kills healthy running scans.
- **Alternatives Rejected and Why:**
  - *Celery/Redis:* Explicit V1 non-goal.
- **Trade-offs and Limitations:** Batch size (`10`) and max runtime (`120s`) bound each trigger invocation; scale to Cloud Tasks if thousands of dependencies must scan simultaneously.
- **Validation Performed:** `backend/tests/test_scheduler_and_recovery.py` (5 passing tests against real PostgreSQL 18 and mocked HTTP).
- **Status:** Final

---

## DEC-041 — Runtime vs Dev Python Dependency Split & Pytest 9.2 Upgrade

- **Date:** 2026-12-19
- **Development Milestone:** M9–M10 — Security hardening and containerization
- **Problem or Context:** `backend/requirements.txt` previously included `pytest 8.4.2`, which carried dev-only advisory `PYSEC-2026-1845` (fix `9.0.3`) and bloated production container images.
- **Options Considered:**
  1. Keep `pytest` in runtime `requirements.txt`.
  2. Split into runtime-only `backend/requirements.txt` (used by `backend/Dockerfile`) and `backend/requirements-dev.txt` (upgrading `pytest>=9.0.3,<10.0`, installed `9.2.0`).
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Removes test tooling from production images and resolves the dev-only advisory cleanly.
- **Trade-offs and Limitations:** Developers install `-r backend/requirements-dev.txt`; Docker installs `-r backend/requirements.txt`.
- **Validation Performed:** Full `pytest` suite (`112 passed` on `pytest 9.2.0`) and `pip-audit` verification (recorded in `docs/evaluation.md`).
- **Status:** Final

---

## DEC-042 — Containerization (PostgreSQL 18 Layout), Same-Origin Nginx Proxy & WIF CI/CD

- **Date:** 2026-12-19
- **Development Milestone:** M10 — Containerization and deployment preparation
- **Problem or Context:** Containerize UPkeep for reproducible local execution and future Google Cloud Run / Cloud SQL / Firebase Hosting deployment without colliding with native macOS PostgreSQL on port `5432` or committing GCP credentials.
- **Options Considered:**
  1. Expose Compose Postgres on host port `5432` and hardcode backend URL in frontend image.
  2. Root-context multi-stage `backend/Dockerfile` (Python 3.12, non-root, runtime deps only, sibling `database/migrations/`), multi-stage `frontend/Dockerfile` (`node:22-alpine` → `nginx:1.27-alpine` on port `8080`, same-origin `/api/` reverse proxy forwarding cookies & CSRF), `compose.yaml` using official PostgreSQL 18 volume `/var/lib/postgresql` with **no host port `5432`**, one-shot `migrate` service, optional `seed` profile, GitHub Actions CI + WIF-guarded `deploy.yml`.
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Preserves native PostgreSQL 18 coexistence, avoids CORS/cookie issues in Compose, keeps migrations out of replica startup, and prepares zero-key WIF cloud deployments without provisioning billable resources early.
- **Trade-offs and Limitations:** Live Google OAuth sign-in awaits user-supplied `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`.
- **Validation Performed:** `docker compose config --quiet` passed; live `docker compose up --build -d` verified (`upkeep-postgres-1` healthy, `upkeep-migrate-1` exit `0` at `0004_auth_rbac_and_settings`, `upkeep-backend-1` healthy `377MB` non-root `upkeep`, `upkeep-frontend-1` `77MB` non-root `nginx`), `PORT=9090` Cloud Run check passed, restart persistence verified (`pillow 9.0.0`, `88` vulns, `13.0.0`, `14,101` ★), zero OAuth canary leakage in backend/Nginx logs, and `buildx` confirmed `linux/amd64` support.
- **Status:** Final

---

## DEC-043 — Registered Identity Independent of Organization Membership & 3-Option Onboarding

- **Date:** 2026-12-20
- **Development Milestone:** M10.1 — Onboarding, membership management & secure join codes
- **Problem or Context:** During manual testing with a second Google account, the onboarding page showed **only** "Create your workspace", misleading users into thinking they had to create a separate organization before being added to an existing team.
- **Options Considered:**
  1. Require users to create a personal org first and delete it after joining.
  2. Treat authenticated Google users independently of org membership (`users` with `0..N` `organization_memberships`, `active_workspace = None`, strict `403` on all org/dep/scan routes) and present **3 equal choices**: (1) Create an Organization, (2) Join with a team code, or (3) Waiting for an Administrator (copy email + Refresh Membership + Sign out).
- **Final Decision:** Option 2. Roles remain **strictly membership-scoped** (no global roles bypassing tenant isolation). Architectural assumption documented: "Admin owns the whole application" is interpreted as owning their **organization workspace** to preserve multi-tenant isolation.
- **Why the Decision Was Selected:** Matches real collaborative SaaS UX (WhatsApp-inspired), eliminates orphan personal orgs, and never exposes org data to unassigned users.
- **Alternatives Rejected and Why:**
  - *Email-domain auto-join:* Unsafe (public domains like `@gmail.com` would breach tenant isolation).
  - *Email invitation SMTP service:* Explicit non-goal (avoids extra infra/cost).
- **Trade-offs and Limitations:** Users who wait for Admin addition click **Refresh membership** manually (no background polling or push sockets).
- **Validation Performed:** `test_unassigned_user_identity_restrictions_and_refresh`, `test_org_creation_rolls_back_atomically_on_membership_failure`, and Vitest onboarding tests.
- **Status:** Final

---

## DEC-044 — Strict Direct Member Addition, Promote/Demote & Last-Admin Protection

- **Date:** 2026-12-20
- **Development Milestone:** M10.1 — Onboarding, membership management & secure join codes
- **Problem or Context:** The earlier `POST /api/orgs/{org_id}/members` endpoint could silently overwrite an existing member's role and allowed submitting `role="admin"`.
- **Options Considered:**
  1. Keep single upsert endpoint.
  2. Split cleanly into: `POST /members` (strict add-only for `member`/`manager`, `409` on duplicate membership, `404` on unregistered email, `422` on `admin`), `PATCH /members/{user_id}` (Admin-only `member` ↔ `manager` + team reassignment, refuses modifying Admins), and `DELETE /members/{user_id}` (Admin-only removal of non-Admins, refuses last Admin removal, clears `active_organization_id`/`active_team_id` on user's sessions immediately while preserving user identity, dependencies, and scan history).
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Prevents accidental privilege overwrites, unauthorized Admin escalation, and stale workspace references while guaranteeing live DB role recalculation on every request.
- **Alternatives Rejected and Why:**
  - *Placeholder user rows before first login:* Risks account-takeover / mismatched Google `sub` binding.
- **Trade-offs and Limitations:** No Admin ownership-transfer or co-Admin promotion UI in V1 (intentional scope boundary to prevent accidental privilege escalation).
- **Validation Performed:** `test_direct_member_management_promote_demote_remove_and_guards` on real PostgreSQL 18.
- **Status:** Final

---

## DEC-045 — Secure Team-Specific Join Codes (128-bit CSPRNG, SHA-256, `FOR UPDATE`, DB Rate Limit)

- **Date:** 2026-12-20
- **Development Milestone:** M10.1 — Onboarding, membership management & secure join codes
- **Problem or Context:** Admins need a frictionless way to onboard teammates manually (e.g., via WhatsApp/Slack) without running email delivery infrastructure or introducing predictable invite links or Redis.
- **Options Considered:**
  1. Plaintext UUID invite stored in DB granting selectable roles.
  2. `organization_join_codes` + `join_code_attempts` tables (migration `0005_org_join_codes`): **128-bit `secrets.token_bytes(16)`** Base32 code (`UPK-XXXXX-...`), **SHA-256 hashed** (`code_hash UNIQUE`), plaintext returned **once** at creation only, default 7-day expiry & 20 max redemptions, composite FK `(organization_id, team_id) -> teams`, **`SELECT ... FOR UPDATE`** row lock preventing concurrent overshoot, **Member-only** access (never demotes existing Manager/Admin; rejects ambiguous Manager cross-team code with `409`), idempotent repeat redemption for existing team Members, and DB-backed **10 invalid attempts / 15 min** per-user rate limit (zero plaintext code logged or stored!).
- **Final Decision:** Option 2.
- **Why the Decision Was Selected:** Strong cryptographic entropy, safe under concurrent load across multiple Cloud Run replicas, zero Redis/email dependencies, and zero privilege escalation via leaked codes.
- **Alternatives Rejected and Why:**
  - *Storing plaintext codes in DB:* Database read leak would allow unauthorized joins.
  - *Redis rate limiter:* Explicit V1 non-goal.
- **Trade-offs and Limitations:** Lost plaintext codes cannot be recovered — Admins revoke and replace them. Expired `join_code_attempts` rows should be pruned periodically in production.
- **Validation Performed:** `test_join_codes_lifecycle_hashing_logging_and_rate_limit` + 4-thread PostgreSQL race test `test_concurrent_join_code_redemptions_respect_max_limit` (exactly 1 succeeded, `redemption_count == 1`).
- **Status:** Final

---

## DEC-046 — Production Firebase Hosting `__session` Cookie Constraint Discovered

- **Date:** 2026-12-20
- **Development Milestone:** M10.1 — Production deployment review
- **Problem or Context:** Reviewing the planned Firebase Hosting → Cloud Run `/api/**` rewrite against official Firebase documentation revealed that Firebase Hosting **strips all incoming cookies except `__session`** before forwarding requests to Cloud Run.
- **Options Considered:**
  1. Keep `upkeep_session` behind Firebase Hosting rewrite *(broken in production!)*.
  2. Keep Firebase Hosting rewrite, rename production cookie to `__session` via `SESSION_COOKIE_NAME=__session`, and return `Cache-Control: private, no-store` on authenticated API responses.
  3. Serve the built React SPA static assets + FastAPI backend from a **single Cloud Run origin** (e.g., Nginx or FastAPI static mount), eliminating CDN cookie stripping and CORS completely.
- **Final Decision:** Documented both Option 2 and Option 3 (recommending **Option 3** as simplest and least error-prone) in `docs/deployment.md` without silently altering the deployment architecture before tomorrow's GCP provisioning.
- **Why the Decision Was Selected:** Prevents a guaranteed production OAuth outage before any cloud resources are created.
- **Alternatives Rejected and Why:**
  - *Option 1:* Confirmed incompatible with Firebase Hosting CDN proxy behavior.
- **Trade-offs and Limitations:** Serving SPA + API from one Cloud Run origin trades Firebase's edge CDN for slightly higher static asset latency (acceptable for ~3,000 users; Cloud CDN can be added later).
- **Validation Performed:** Verified against official Firebase Hosting cookie-forwarding documentation (`search_web` cited in M10.1).
- **Status:** Superseded by `DEC-047` (single Cloud Run HTTPS origin selected for M11)

---

## DEC-047 — Single Cloud Run Origin Architecture for M11

- **Date:** 2026-12-20
- **Development Milestone:** M10.2 — Final pre-deployment acceptance
- **Problem or Context:** `DEC-046` identified that Firebase Hosting strips all cookies except `__session` on Cloud Run rewrites.
- **Options Considered:**
  1. Rename session cookie to `__session` + add `Cache-Control: private, no-store` behind Firebase Hosting.
  2. Serve built React SPA static files and FastAPI API from a **single Cloud Run HTTPS origin** (Nginx + FastAPI, or FastAPI static mount) with Cloud SQL PG 18, Secret Manager, Cloud Scheduler, Artifact Registry, Cloud Run migration/provisioning jobs, and Cloud Logging.
- **Final Decision:** Option 2 for M11 deployment.
- **Why the Decision Was Selected:** Zero CDN cookie stripping, zero cross-origin CORS issues, identical same-origin routing to local Docker Compose, and simpler single-service deployment for ~3,000 users.
- **Alternatives Rejected and Why:**
  - *Firebase Hosting rewrite:* Adds cookie-name coupling and cache-header fragility.
- **Trade-offs and Limitations:** Static assets served by Cloud Run instead of Firebase edge CDN (Cloud CDN can be added later if global edge latency warrants it).
- **Validation Performed:** Planned architecture documented in `docs/deployment.md`; no cloud resources provisioned yet.
- **Status:** Final (target for M11)

---

## DEC-048 — Restricted Demo Authentication (`demo_credentials`, Argon2id & Sandbox Isolation)

- **Date:** 2026-12-20
- **Development Milestone:** M10.2 — Demo authentication and assessor accounts
- **Problem or Context:** Progress Software assessors must be able to evaluate Admin, Manager, and Member workflows immediately without personal Google accounts or manual approval, while keeping Google OAuth as the primary login mechanism and preventing demo accounts from ever reaching real-user data.
- **Options Considered:**
  1. Add a nullable `password_hash` column directly on `users` and allow bypass login endpoints.
  2. Separate **`demo_credentials`** table (Argon2id via `argon2-cffi 25.1.0`, `is_active`, `expires_at`), **`demo_login_attempts`** table (SHA-256 hashed identifiers, advisory-locked slot reservation before CPU hashing so concurrent brute-force requests cannot bypass limits), `auth_provider IN ('google', 'demo')`, and `organizations.is_demo` flag (`UPkeep Demo Engineering` sandbox). Enforce sandbox separation across `list_user_organizations`, `_require_org_role`, `add_org_member`, `create_organization_with_initial_team`, `redeem_join_code`, and `get_current_session` (live `DEMO_LOGIN_ENABLED` + expiry checks).
- **Final Decision:** Option 2 (migration `0006_demo_auth_sandbox`). Disabled by default (`DEMO_LOGIN_ENABLED=false`). Explicit idempotent CLI (`python -m app.cli_demo`), rejecting weak passwords in production.
- **Why the Decision Was Selected:** Cleanly separates OAuth and local credentials, prevents cross-sandbox escapes even via crafted REST requests, never stores plaintext passwords or links demo accounts to Google identities by email, and lets assessors sign out/disable demo access cleanly after evaluation.
- **Alternatives Rejected and Why:**
  - *Auth bypass / hardcoded passwords:* Unacceptable security risk.
  - *Redis rate limiting:* Explicit non-goal.
- **Trade-offs and Limitations:** Shared assessor accounts cannot distinguish individual assessors in audit logs; production demo passwords must be rotated/provisioned via Secret Manager / Cloud Run Job and disabled after the 14-day assessment window.
- **Validation Performed:** `backend/tests/test_demo_auth.py` (idempotent provisioning, weak-password rejection, Argon2id verification, all 7 logins, cross-origin login CSRF `403`, CSRF enforcement, Admin/Manager/Member RBAC, cross-sandbox isolation, live disable invalidating active sessions, 6-thread concurrent rate-limit test) + `frontend/src/App.test.tsx`.
- **Status:** Final

---

## DEC-049 — Least-Privilege CI PostgreSQL Bootstrap & Async RTL Test Stabilization

- **Date:** 2026-12-20
- **Development Milestone:** M10.3 — Resolve confirmed GitHub Actions CI failures
- **Problem or Context:** GitHub Actions failed on two checks: (1) `test_database_role_is_least_privilege` saw `rolsuper=True` because `.github/workflows/ci.yml` passed `upkeep_test_user` as `POSTGRES_USER` (which the official PostgreSQL Docker image creates as a bootstrap superuser); (2) `App.test.tsx` queried `screen.getByRole('button', { name: 'Promote to Manager' })` synchronously before `SettingsPage`'s async `loadAdminData()` resolved.
- **Options Considered:**
  1. Skip/weaken `test_database_role_is_least_privilege` in CI and add `setTimeout` sleeps in `App.test.tsx`.
  2. Bootstrap the CI `postgres:18` service as `postgres`, create explicit least-privilege `upkeep_dev_user` / `upkeep_test_user` (`LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT`) and isolated databases with `PUBLIC` revoked via `psycopg(..., autocommit=True)`, assert `pg_roles` attributes before running Alembic/pytest, and switch `App.test.tsx` to `await screen.findByText('member@example.com')` + `await screen.findByRole('button', { name: 'Promote to Manager' })`.
- **Final Decision:** Option 2. Also caught a `.one()` vs `.fetchone()` cursor bug inside the new CI snippet via an isolated local Linux `postgres:18` container repro before pushing.
- **Why the Decision Was Selected:** Matches real production least-privilege discipline (also noted in `deploy.yml` for Cloud SQL), keeps every security test intact, and eliminates timing races without arbitrary sleeps.
- **Alternatives Rejected and Why:**
  - *Weakening tests / sleeps:* Masks real privilege misconfigurations and causes flaky CI.
- **Trade-offs and Limitations:** Local passing runs do not guarantee reproducible CI — isolated container reproduction caught the exact difference between macOS native Postgres setup and GitHub Actions' `postgres:18` bootstrap behavior.
- **Validation Performed:** Isolated Linux `postgres:18` + `upkeep-backend` repro container, 5 consecutive Vitest runs, `tsc -b --noEmit && vite build`, `npm audit`, `pip-audit`, and `git diff --check`.
- **Status:** Final

---

## DEC-050 — Single-Origin FastAPI SPA Serving, Production Multi-Stage Dockerfile & Cloud SQL `db-f1-micro` Plan

- **Date:** 2026-12-20
- **Development Milestone:** M11 — Production deployment preparation on Google Cloud
- **Problem or Context:** Following `DEC-047`, M11 requires a single-origin production container for Google Cloud Run (`causal-block-518214-t8`, `asia-south1`) that serves both the React SPA and FastAPI API over one HTTPS origin, preserves API JSON `404` responses, runs non-root on `PORT`, prevents cookie/CSRF issues, and stays cost-effective on Free Trial promotional credits (`₹27,732.38`).
- **Options Considered:**
  1. Run Nginx + Uvicorn together inside one container (two processes, supervisord/entrypoint complexity).
  2. Serve compiled Vite static assets (`STATIC_DIR=/workspace/frontend/dist`) directly from FastAPI inside a 3-stage root `Dockerfile` (`node:22-alpine` → `python:3.12-slim` builder → `python:3.12-slim` non-root runtime), paired with Cloud SQL PostgreSQL 18 Enterprise `db-f1-micro` (single-zone, 10 GB SSD, no HA, no replicas).
- **Final Decision:** Option 2. `STATIC_DIR` defaults to `None` so local development, unit tests, and Docker Compose keep identical behavior. When set, FastAPI serves `/` and deep links via `index.html` (`no-cache`), `/assets/*` with `immutable`, strictly returns JSON `404` for `/api` and `/api/*`, blocks traversal with `is_relative_to(static_root)`, and adds `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Cache-Control: no-store` on `/api/*`. Also fixed a thread-unsafe `patch.object` placement in `tests/test_demo_auth.py` and added missing `FRONTEND_URL`/`GOOGLE_REDIRECT_URI`/`BACKEND_CORS_ORIGINS`/`DEMO_LOGIN_ENABLED` wiring in `.github/workflows/deploy.yml` (plus optional `GITHUB_TOKEN` secret handling).
- **Why the Decision Was Selected:** Single-process container simplifies Cloud Run lifecycle and logging (`--no-access-log`), produces a compact image (`378MB` disk / `81.8MB` compressed), keeps zero dev dependencies or `.env*` files, and keeps `upkeep_session` (`HttpOnly; SameSite=Lax; Secure`) working natively without CORS or CDN cookie stripping.
- **Alternatives Rejected and Why:**
  - *Nginx + Uvicorn in one container:* Unnecessary multi-process complexity for ~3,000-user scale.
  - *Firebase Hosting + Cloud Run:* Cookie-stripping hazard (`DEC-046`).
  - *Cloud SQL Enterprise Plus 30-day showcase:* Oversized (8 vCPU / 64 GB); `db-f1-micro` Enterprise draws minimally from the 90-day promotional credit.
- **Trade-offs and Limitations:** Argon2id (`memory_cost=65536` = 64 MiB/concurrent login) shares the Cloud Run container memory budget; approved production sizing uses `1Gi` RAM with `--concurrency=10` (10 × 64 MiB worst-case bursts fit comfortably alongside ~140 MiB Python RSS) and `min=0, max=3`. `db-f1-micro` is single-zone with no HA (acceptable for assessment; upgrade to `db-g1-small`+ for sustained production).
- **Budget & Cost Guard:** Existing `UPkeep-Deployment-Budget` (`fa865a48-2cbb-4a1e-b9d3-3cd6e1f8605a`) updated to `2000 INR` with `EXCLUDE_ALL_CREDITS`, scoped to `projects/408516373258`, with actual-spend alerts at `25%`, `50%`, `75%`, `90%`, and `100%`.
- **Validation Performed:** `backend/.venv/bin/pytest -q` (`121 passed, 3 warnings`), `frontend` Vitest (`15 passed`), `tsc -b --noEmit && vite build`, `npm audit` (`0` vulns), `pip-audit` (`No known vulnerabilities found` for runtime & dev), `docker build -f Dockerfile -t upkeep-prod:local .`, non-root/no-pytest/no-env inspection, standalone `PORT=9090` smoke tests (SPA, deep link, immutable assets, JSON `404`, traversal `404`, security headers), and DB-backed `APP_ENV=production` smoke tests (`/api/health/ready` `200`, `/api/dependencies` `401`, `/api/auth/me` `401`, evil-Origin demo login `403`).
- **Status:** Deployed (`upkeep-00002-4hz` at `https://upkeep-408516373258.asia-south1.run.app`, Cloud SQL `upkeep-pg18`, WIF + Scheduler + Monitoring configured)

---

## DEC-051 — Live Production Deployment on Cloud Run & Cloud SQL PostgreSQL 18

- **Date:** 2026-12-20
- **Development Milestone:** M11 — Production deployment on Google Cloud
- **Problem or Context:** Deploy the verified single-origin container (`6bca5f7`) to `causal-block-518214-t8` (`asia-south1`) under approved sizing, least-privilege IAM, zero Authorized Networks on Cloud SQL, isolated production demo accounts, daily Cloud Scheduler scans, uptime monitoring, and ₹2,000 budget protection.
- **Final Implementation:**
  - **Budget:** Updated `UPkeep-Deployment-Budget` (`fa865a48-2cbb-4a1e-b9d3-3cd6e1f8605a`) to `2000 INR`, `EXCLUDE_ALL_CREDITS`, scoped to `projects/408516373258`, actual-spend alerts at `25%`, `50%`, `75%`, `90%`, `100%`.
  - **Database:** `upkeep-pg18` (`POSTGRES_18`, `ENTERPRISE`, `db-f1-micro`, 10 GB SSD, `ZONAL`, daily backup `02:00`, 7 retained backups, empty Authorized Networks). Created `upkeep_prod` and bootstrapped `upkeep_migrator` + `upkeep_app` via a temporary one-shot Unix-socket Cloud Run Job (`upkeep-db-bootstrap`, deleted immediately along with 3 temporary secrets). Verified both roles have `(rolsuper, rolcreatedb, rolcreaterole, rolbypassrls, rolinherit) = (False, False, False, False, False)` and `member_of = []` (not in `cloudsqlsuperuser`), with `ALTER DEFAULT PRIVILEGES FOR ROLE upkeep_migrator` granting DML/sequence access to `upkeep_app`.
  - **Migrations & Demo Sandbox:** `upkeep-migrate` (`upkeep-migrate-lwnj8`) applied `0001`–`0006`. `upkeep-demo-provision` (`upkeep-demo-provision-4lshm`, running as `upkeep-migrator` SA with job-only `DEMO_*_PASSWORD` secrets) provisioned `UPkeep Demo Engineering`, 2 teams, 7 accounts (24-char generated passwords saved only to gitignored `.env.demo.prod` `chmod 600` + Secret Manager), 6 dependencies, and 6 real completed PyPI/OSV/GitHub scans (`88` real vulnerability advisories in AI Engineering).
  - **Service & Automation:** Cloud Run `upkeep` (`upkeep-00002-4hz`, `1` vCPU, `1Gi`, `--concurrency=10`, `min=0`, `max=3`, `upkeep-runtime` SA), Cloud Scheduler `upkeep-scheduled-scans` (`0 3 * * *` `Asia/Kolkata`, verified HTTP `200` in structured JSON logs), Cloud Monitoring HTTPS uptime check `upkeep-prod-ready`, and GitHub Actions WIF pool `github-actions` / provider `github-oidc` restricted to `Likith-04/UpKeep` `refs/heads/main`.
- **Remaining Manual Actions:** Register production redirect URI in Google Cloud Console OAuth client, configure GitHub Actions repository variables/secrets to unlock `deploy.yml`, and manually verify browser Google OAuth sign-in.
- **Status:** Final (deployed and API/RBAC/CSRF/Scheduler smoke-verified)
