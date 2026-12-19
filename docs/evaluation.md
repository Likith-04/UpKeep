# UPkeep V1 Evaluation & Test Tracking

This document tracks **actual** verification results for each milestone, alongside known limitations. No result is recorded until the corresponding check or test has actually been executed.

---

## Automated Testing Strategy

- **Backend (`pytest`):** Request schema validation, isolated provider clients (PyPI, OSV.dev, GitHub) using mocked HTTP responses, normalization logic, database persistence, and full scan orchestration including partial-failure paths. Automated tests do **not** depend on live external APIs.
- **Frontend (`Vitest` + React Testing Library):** Form validation, loading states, empty states, error/partial-failure states, and rendering of returned backend data.
- **Controlled Live Integration Checks:** Executed manually against real PyPI, OSV.dev, and GitHub endpoints (e.g., `pillow` `9.0.0`, a current package with no known advisories, a package without a GitHub URL, and a nonexistent package).

---

## Milestone Verification Log

### M0 — Project Inspection and Setup (2026-12-19)

| Check | Expected Result | Actual Result | Status |
| --- | --- | --- | --- |
| Workspace inspection | Empty project directory confirmed; no existing files overwritten | Empty directory confirmed via `ls -la` | Pass |
| Local toolchain check | Python, Node/npm, Git, PostgreSQL client available | Python `3.12.10`, Node `v24.13.0`, npm `11.6.2`, Git `2.54.0`, `psql 18.4`, `uv` available | Pass |
| Git initialization | Repository initialized on `main` branch | Initialized empty Git repo on `main` | Pass |
| `.gitignore` secret protection | `.env`, `.env.local`, `backend/.env` ignored; `backend/.env.example` allowed | Verified via `git check-ignore -v`: `.env`, `.env.local`, `backend/.env`, `frontend/.env.production`, `node_modules/`, `backend/.venv/`, and `secrets/key.pem` ignored; `backend/.env.example` negated (`!.env.example`) | Pass |
| Directory & documentation scaffold | Planned folders, `README.md`, `UPkeep_DECISION_LOG.md`, and `docs/*` present | Verified via `find . -maxdepth 5 -not -path './.git*' \| sort` — all planned folders, `backend/.env.example`, `README.md`, `UPkeep_DECISION_LOG.md`, and `docs/{architecture,workflow,evaluation}.md` present | Pass |

### M1 — Basic Application Foundation (2026-12-19)

| Check | Expected Result | Actual Result | Status |
| --- | --- | --- | --- |
| M0 Git checkpoint | `main` tracks `origin/main`, M0 committed & clean | `dc8775b (HEAD -> main, origin/main) chore: initialize UPkeep project`, clean working tree | Pass |
| Backend unit tests (`pytest -v`) | Root, health, Pydantic schema, CORS, and error-handling tests pass | `9 passed, 1 warning in 0.02s` (Starlette deprecation warning recommending `httpx2` instead of `httpx`) | Pass |
| Frontend unit tests (`npm test` / Vitest) | Dashboard render, loading, connected, disconnected, Retry, and API client validation pass | `Test Files 2 passed (2)`, `Tests 8 passed (8)` in `562ms` (`src/services/api.test.ts` 3, `src/App.test.tsx` 5) | Pass |
| TypeScript validation + production build (`npm run build`) | `tsc -b --noEmit` and `vite build` exit `0` | Exit `0`; `dist/index.html` `0.48 kB`, CSS `12.74 kB`, JS `240.78 kB` built in `673ms` | Pass |
| Live HTTP & CORS check (`curl -i`) | `GET /` and `GET /api/health` return `200 OK` with expected JSON and `Access-Control-Allow-Origin: http://localhost:5173` | Both returned `200 OK`; `GET /` -> `{"message":"Welcome to UPkeep API","status":"running"}`; `GET /api/health` -> `{"status":"healthy","application":"UPkeep API","version":"0.1.0"}` with `access-control-allow-origin: http://localhost:5173` and `access-control-allow-credentials: true` | Pass |
| Live browser integration (`http://localhost:5173`) | Styled UI renders, connects to real backend, Retry triggers fresh request, zero console/CORS errors | Verified via browser verifier + screenshot (`1280x800`): displayed `UPkeep API`, `Healthy`, `0.1.0`, `Last Successful Check` updated from `09:16:43` to `09:16:58` after clicking `Retry`; `0` console errors; Uvicorn logged 3 `GET /api/health` `200 OK` requests (2 on dev StrictMode mount + 1 on Retry) | Pass |
| Secret protection (`.gitignore`) | `.env` files ignored; `.env.example` tracked | Verified below in Git checkpoint | Pass |

### M1 Final Security & Validation Checkpoint (2026-12-19)

#### 1. Frontend Dependency Security Audit (`npm audit`)
- **Production audit (`npm --prefix frontend audit --omit=dev`):** **0 vulnerabilities** (exit `0`; 3 prod packages: `react`, `react-dom`, `lucide-react`).
- **Full audit (`npm --prefix frontend audit`):** **3 vulnerabilities (1 moderate, 2 critical)** — **all `devDependencies`**, all introduced via direct dev dependency `vitest@3.2.7` (`^3.1.4`).

| Package (Installed) | Severity | Advisory IDs | Type & Chain (`npm explain`) | Prod or Dev | Applicable to UPkeep? | Patched Version / Remediation |
| --- | --- | --- | --- | --- | --- | --- |
| `tinypool` `1.1.1` | Critical | `GHSA-5gmw-xhrv-c9v3` (CWE-1321, `<=2.1.0`), `GHSA-85c8-ppgw-ccpr` (CWE-94/CWE-1321, `<2.1.2`) | Transitive via `vitest@3.2.7` → `tinypool@"^1.1.1"` | Dev only | **No runtime/browser exposure.** Local test runner only; UPkeep executes only trusted local tests with no untrusted worker/`run()` options. | `tinypool >=2.1.2` (requires breaking `vitest` major upgrade to `5.1.2`; deferred pending approval per `DEC-015`). |
| `@vitest/mocker` `3.2.7` | Moderate | `GHSA-82fw-gwwq-j7x9` (CWE-22, CVSS 5.9, `>=2.1.0 <4.1.11`), `GHSA-qxg6-89mg-rqv8` (CWE-94/116/306, CVSS 4.7, `>=2.1.0-beta.7 <4.1.12`) | Transitive via `vitest@3.2.7` → `@vitest/mocker@"3.2.7"` | Dev only | **No runtime/browser exposure.** UPkeep does not expose a Vitest dev/browser server or use redirect/manual mock registration. | `@vitest/mocker >=4.1.12` (requires breaking `vitest` major upgrade to `>=4.1.12` / `5.1.2`; deferred pending approval). |
| `vitest` `3.2.7` | Critical (rollup) | Direct `GHSA-82fw-gwwq-j7x9` (moderate, `>=2.1.0 <4.1.11`) + rollup from `tinypool` & `@vitest/mocker` | Direct `devDependency` (`vitest@"^3.1.4"`) | Dev only | Same as above — local trusted tests only, not bundled in `dist/`. | `vitest@5.1.2` (`isSemVerMajor: true`); **not** applied via `npm audit fix --force`. |

**Remaining risk & mitigation:** Dev-only advisories remain until a deliberate major `vitest` upgrade is approved. Mitigated by restricting Vitest to offline/local execution on trusted repository code only.

#### 2. Configuration Review
- **CORS (`allow_credentials`):** Changed from `True` to `False` in `backend/app/main.py` (`DEC-014`) because M1 uses no cookies or credentialed requests. Explicit origin `http://localhost:5173` matches documented Vite dev URL; wildcard `*` remains rejected by `Settings`.
- **Starlette / `httpx` deprecation warning:** Kept `httpx` (`DEC-014`) because tests pass and `httpx` is the planned provider client for M3–M5; no unnecessary `httpx2` dependency added.

#### 3. Regression & Live Failure/Recovery Verification

| Check | Expected Result | Actual Result | Status |
| --- | --- | --- | --- |
| Backend unit tests (`pytest -v`) | All tests pass; CORS omits `access-control-allow-credentials` | `9 passed, 1 warning in 0.03s` | Pass |
| Frontend unit tests (`npm --prefix frontend test`) | All Vitest tests pass | `Test Files 2 passed (2)`, `Tests 8 passed (8)` in `694ms` | Pass |
| TypeScript + production build (`npm --prefix frontend run build`) | `tsc -b --noEmit` and `vite build` exit `0` | Exit `0`; `dist/index.html` `0.48 kB`, CSS `12.74 kB`, JS `240.78 kB` built in `710ms` | Pass |
| Live HTTP & CORS check (`curl -i`) | `200 OK`, `access-control-allow-origin: http://localhost:5173`, **no** `access-control-allow-credentials` | Confirmed `200 OK`, `access-control-allow-origin: http://localhost:5173`, `vary: Origin`, no credentials header, JSON `{"status":"healthy","application":"UPkeep API","version":"0.1.0"}` | Pass |
| Failure/Recovery Phase 1 (Connected) | Live dashboard shows real backend info | `Backend API Connected`, `UPkeep API`, `Healthy`, `0.1.0`, `Last Successful Check: 19 Dec 2026, 09:35:04`; `0` console/CORS errors (`final_step_16.png`) | Pass |
| Failure/Recovery Phase 2 (Backend stopped → Retry) | Transitions to `Disconnected`; clears stale health data | `Backend API Disconnected`, alert `Unable to connect to the backend API` / `Unable to reach the backend API at http://localhost:8000. Make sure FastAPI is running.`; `UPkeep API`, `Healthy`, `0.1.0`, and `09:35:04` completely cleared; `Retry` re-enabled (`final_step_22.png`) | Pass |
| Failure/Recovery Phase 3 (Backend restarted → Retry) | Restores `Connected` with new timestamp, clears alert, no polling | `Connected`, `UPkeep API`, `Healthy`, `0.1.0`, `Last Successful Check: 19 Dec 2026, 09:35:54`; `0` alerts, `0` console errors; Uvicorn logged exactly 1 `GET /api/health` `200 OK` (`final_step_28.png`) | Pass |

### M1 Final Dependency Remediation & Regression Checkpoint (2026-12-19)

#### Remediation Summary (`DEC-016`, supersedes `DEC-015`)
- **Upgrade applied:** `vitest` **`3.2.7` (`^3.1.4`) → `4.1.12` (`^4.1.12`)** (smallest supported major version that removes `tinypool` and ships `@vitest/mocker@4.1.12`; `npm audit fix --force` and `vitest@5.1.2` were **not** used).
- **Dependency diff:** `added 3 packages, removed 10 packages, changed 13 packages, audited 176 packages`.
- **Dependency check (`npm ls vitest @vitest/mocker tinypool`):** `vitest@4.1.12` → `@vitest/mocker@4.1.12`; **`tinypool` completely removed**.
- **Config / test changes:** None required; all existing test cases and assertions preserved intact.

| Check | Command | Actual Result | Status |
| --- | --- | --- | --- |
| Clean install (`npm ci`) | `npm --prefix frontend ci` | Exit `0`; `added 169 packages, audited 176 packages in 2s`, `found 0 vulnerabilities` | Pass |
| Full security audit | `npm --prefix frontend audit` | Exit `0`; **`found 0 vulnerabilities`** | Pass |
| Production security audit | `npm --prefix frontend audit --omit=dev` | Exit `0`; **`found 0 vulnerabilities`** | Pass |
| Frontend Vitest tests | `npm --prefix frontend test` (`vitest v4.1.12`) | `Test Files 2 passed (2)`, `Tests 8 passed (8)` in `504ms` | Pass |
| Backend pytest tests | `cd backend && .venv/bin/pytest -v` | `9 passed, 1 warning in 0.03s` | Pass |
| TypeScript validation | `npm --prefix frontend run typecheck` (`tsc -b --noEmit`) | Exit `0` (no errors) | Pass |
| Frontend production build | `npm --prefix frontend run build` | Exit `0`; `dist/index.html` `0.48 kB`, CSS `12.74 kB`, JS `240.78 kB` (`732ms`) | Pass |
| Live Failure/Recovery Phase 1 (Connected) | Open `http://localhost:5173` with FastAPI running | `Backend API Connected`, `UPkeep API`, `Healthy`, `0.1.0`, `Last Successful Check: 19 Dec 2026, 09:41:45`; `0` console/CORS errors (`final_step_34.png`) | Pass |
| Live Failure/Recovery Phase 2 (Disconnected) | Stop FastAPI, click `Retry` (no reload) | `Backend API Disconnected`, alert shown, stale data (`UPkeep API`, `Healthy`, `0.1.0`, `09:41:45`) completely cleared, `Retry` re-enabled (`final_step_40.png`) | Pass |
| Live Failure/Recovery Phase 3 (Recovered) | Restart FastAPI, click `Retry` (no reload) | Restored `Connected`, `UPkeep API`, `Healthy`, `0.1.0`, `Last Successful Check: 19 Dec 2026, 09:42:38`, `0` alerts, `0` console/CORS errors; Uvicorn logged 1 `GET /api/health` `200 OK` (`final_step_46.png`) | Pass |

### M2–M8
*Not started yet. Entries will be added as each milestone is implemented and tested.*

---

## Known Limitations (as of M1 Completion)

1. No database (PostgreSQL / SQLAlchemy / Alembic) or external provider integrations (PyPI, OSV.dev, GitHub) exist yet — scheduled for M2–M6.
2. `GET /api/health` reports backend process liveness only (does not validate database or provider health).
3. Sidebar navigation items `Dependencies`, `Security`, and `Activity` are intentionally disabled (`Soon`) until their milestones.
4. `fastapi.testclient` prints a `StarletteDeprecationWarning` preferring `httpx2` over `httpx` during `pytest` (`DEC-014`).
5. `vitest` is on `4.1.12` (0 vulnerabilities); major version `5.x` exists as `latest` and was intentionally not installed to keep the upgrade minimal (`DEC-016`).
6. No PostgreSQL/Supabase `DATABASE_URL` or optional `GITHUB_TOKEN` has been configured yet (needed starting in M2 / live integration checks).
