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

### M2 — Database Foundation (2026-12-19)

| Check | Command / Verification | Actual Result | Status |
| --- | --- | --- | --- |
| M1 Git checkpoint | `git status -sb`, `git log -n 5 --oneline --decorate` | Clean `main...origin/main` at `438a046 feat: add frontend and backend foundation` | Pass |
| Local PostgreSQL 18 installation | `which psql`, `psql --version`, `pg_isready -h localhost -p 5432` | `/Library/PostgreSQL/18/bin/psql` (`18.4`); server accepting connections on `localhost:5432` | Pass |
| Live PostgreSQL connectivity & roles | `psycopg.connect` via `backend/.env` | `dev OK: db=upkeep_dev user=upkeep_dev_user pg=18.4 super=False createdb=False createrole=False bypassrls=False`; `test OK: db=upkeep_test user=upkeep_test_user pg=18.4 super=False createdb=False createrole=False bypassrls=False` | Pass |
| Cross-database role isolation | Attempt `test_user -> upkeep_dev` and `dev_user -> upkeep_test` | Both blocked: `User does not have CONNECT privilege.` | Pass |
| `backend/.env` secret hygiene | Check key names only + `git check-ignore -v backend/.env` | All 6 keys set; ignored by `.gitignore:2:.env` | Pass |
| M2 backend dependencies | `pip install -r backend/requirements.txt` | Installed `sqlalchemy-2.1.10`, `psycopg-3.3.10`, `psycopg-binary-3.3.10`, `alembic-1.20.1` | Pass |
| Alembic migration & drift check (`upkeep_dev`) | `alembic downgrade base && alembic upgrade head && alembic current && alembic check` | `0001_initial_schema (head)`, `No new upgrade operations detected.`, 0 warnings; all 8 tables + `alembic_version` present | Pass |
| PostgreSQL integration tests (`upkeep_test`) | `cd backend && .venv/bin/pytest -m integration -v` | **`9 passed, 14 deselected, 1 warning in 0.38s`** (includes `upgrade -> downgrade -> upgrade`, isolation, composite FK, JSONB, CHECK fix per `DEC-019`, rollback, cascades) | Pass |
| Backend unit tests (offline) | `cd backend && .venv/bin/pytest -m "not integration" -v` | **`14 passed, 9 deselected, 1 warning in 0.18s`** (`test_config.py` 5 + `test_health.py` 9) | Pass |
| Demo seed script idempotency | Executed `database/seed.sql` twice against `upkeep_test`, then cleaned up | `SEED_IDEMPOTENCY_OK: 1` (zero duplicates, zero leftover test rows) | Pass |
| Frontend regression tests + build + audit | `npm test && npm run build && npm audit && npm audit --omit=dev` | Vitest `4.1.12`: **`8 passed`** (`637ms`); `tsc + vite build`: exit `0` (`736ms`); full & prod `npm audit`: **`0` vulnerabilities** | Pass |
| Live FastAPI smoke check | `uvicorn` + `curl -i` on `/` and `/api/health` (`Origin: http://localhost:5173`) | Both `200 OK`; `access-control-allow-origin: http://localhost:5173`, no credentials header, expected JSON payloads | Pass |

#### Real Bug Caught by Live PostgreSQL Testing (`DEC-019`)
- Initial `test_check_constraints_reject_invalid_rows` failed because SQLAlchemy stores Python `None` as JSON literal `'null'::jsonb`, which satisfies SQL `IS NOT NULL`. Fixed with `JSONB(none_as_null=True)` and `jsonb_typeof(response_json) IN ('object', 'array')`, re-migrated both databases, and re-ran all 9 integration tests cleanly (`9 passed`).

### M2 Final Completion & Architecture Corrections (2026-12-19)

| Check | Command / Verification | Actual Result | Status |
| --- | --- | --- | --- |
| Alembic incremental migration `0002_dep_identity_history` (`upkeep_dev`) | Offline `--sql` review → `alembic upgrade head && history && current && check` (no downgrade on dev!) | `0002_dep_identity_history (head)`, `No new upgrade operations detected.`, `0` warnings; all 7 FKs verified `ON DELETE RESTRICT` | Pass |
| Alembic `0002` + rollback safety (`upkeep_test`) | `alembic -x target=test upgrade head && current && check` (plus `0002 -> 0001 -> 0002` inside test fixture) | `0002_dep_identity_history (head)`, `No new upgrade operations detected.` | Pass |
| Backend unit tests (offline) | `cd backend && .venv/bin/pytest -m "not integration" -v` | **`47 passed, 18 deselected, 1 warning in 0.13s`** (`test_config.py` 10, `test_dependency_service.py` 28, `test_health.py` 9) | Pass |
| PostgreSQL 18 integration tests (`upkeep_test`) | `cd backend && .venv/bin/pytest -m "integration and not api" -v` | **`11 passed, 54 deselected, 1 warning in 0.38s`** (connectivity, least-privilege, cross-DB isolation, composite FK, canonical uniqueness, raw/processed + `JSONB`, provider uniqueness/CHECKs, `ON DELETE RESTRICT`, rollback, `dependency_summary.sql`) | Pass |
| API integration tests (`upkeep_test`) | `cd backend && .venv/bin/pytest -m api -v` | **`7 passed, 58 deselected, 1 warning in 0.21s`** (liveness/readiness, register/list/retrieve/pagination, `409` dup/equiv, `422` invalid/extra tenant fields, workspace scoping, prod `403` & unseeded `503`) | Pass |
| Demo seed script idempotency (`database/seed.sql`) | Executed twice against `upkeep_test` + RESTRICT cleanup; seeded `upkeep_dev` | `SEED_IDEMPOTENCY_AND_RESTRICT_CLEANUP_OK: 1`; `upkeep_dev` seeded with `local-workspace`/`default` + `pillow 9.0.0` | Pass |
| SQL demonstration (`database/queries/dependency_summary.sql`) | Executed via `test_dependency_summary_sql_demonstration_queries` (4 rows: 2-vuln, clean 0, OSV-failed NULL, never-scanned NULL) | Exact match: `total=4, never_scanned=1, with_known_vulnerabilities=1, osv_clean=1, security_unknown=1` (zero fan-out double-counting) | Pass |
| Live API verification (Scenarios 1–15) | Uvicorn on `8000` (PG 18) + restart + isolated unreachable-DB Uvicorn on `8001` | All 15 passed: `health` `200`, `ready` `200`, `POST My_Package 1.0.0` `201` (`my-package`/`1`), list/get `200`, dup/equiv `409`, invalid `422`, missing `404`, pagination `200`, restart persistence `200`, isolated DB-down liveness `200` + readiness `503` safe JSON, recovery `200` | Pass |
| Frontend regression tests + build | `npm --prefix frontend test && npm --prefix frontend run build` | Vitest `4.1.12`: **`8 passed`** (`608ms`); `tsc -b --noEmit && vite build`: exit `0` (`690ms`) | Pass |
| Frontend security audits | `npm --prefix frontend audit` & `--omit=dev` | **`found 0 vulnerabilities`** (both full and prod) | Pass |
| Python security audit | `uvx --from pip-audit pip-audit -r backend/requirements.txt` | **0 runtime vulnerabilities**; 1 dev/test-only finding: `pytest 8.4.2` (`PYSEC-2026-1845`, fix `9.0.3` — not blindly force-upgraded in M2) | Info |

### M3–M6 — Data Collection, Processing & Scan Orchestration (2026-12-19)

| Check | Command / Verification | Actual Result | Status |
| --- | --- | --- | --- |
| Migration `0003_scan_lock_and_archived` (`upkeep_dev` & `upkeep_test`) | `alembic upgrade head && current && check` (forward-only on dev) | `0003_scan_lock_and_archived (head)`, **`No new upgrade operations detected.`** on both DBs | Pass |
| Backend unit tests (offline + `MockTransport`) | `cd backend && .venv/bin/pytest -m "not integration" -v` | **`73 passed, 24 deselected, 1 warning in 3.21s`** (`test_config` 10, `test_dependency_service` 28, `test_health` 9, `test_health_evaluator` 4, `test_providers` 22) | Pass |
| PostgreSQL 18 integration tests (`upkeep_test`) | `cd backend && .venv/bin/pytest -m "integration and not api" -v` | **`11 passed, 86 deselected, 1 warning in 0.41s`** | Pass |
| API & scan integration tests (`upkeep_test`) | `cd backend && .venv/bin/pytest -m api -v` | **`13 passed, 84 deselected, 1 warning in 4.95s`** (complete, partial, no-GitHub `not_applicable`, failed, overlapping lock `409`, history/pagination/`/latest`/workspace isolation) | Pass |
| Frontend regression tests + build | `npm --prefix frontend test && npm --prefix frontend run build` | Vitest `4.1.12`: **`8 passed`** (`655ms`); `tsc -b --noEmit && vite build`: exit `0` (`728ms`) | Pass |
| Frontend security audits | `npm --prefix frontend audit` & `--omit=dev` | **`found 0 vulnerabilities`** (both full and prod) | Pass |
| Python security audit | `uvx --from pip-audit pip-audit -r backend/requirements.txt` *(from M2; no new packages added beyond already-installed `packaging`)* | **0 runtime vulnerabilities**; 1 dev-only finding: `pytest 8.4.2` (`PYSEC-2026-1845`, fix `9.0.3` — deferred to CI/containerization phase) | Info |

#### Controlled Live Scans Against Real PyPI, OSV.dev & GitHub APIs (`upkeep_dev`)

| Package & Version | Scan Status | Providers (`HTTP`) | PyPI Latest | OSV Vulns | GitHub Repo & Metrics | Health Indicators (`overall`) |
| --- | --- | --- | --- | --- | --- | --- |
| `pillow` `9.0.0` | `completed` | PyPI `200`, OSV `200`, GH `200` | `13.0.0` (`2026-10-17`) | **`88`** | `python-pillow/Pillow` (`14,101` ★, `2,729` forks, `108` open issues, `archived=False`, pushed `2026-12-19`) | `vulnerabilities_detected` / `update_available` / `recently_active` (**`needs_attention`**) |
| `requests` `2.19.0` | `completed` | PyPI `200`, OSV `200`, GH `200` | `2.34.2` (`2026-05-15`) | **`10`** | `psf/requests` (`54,885` ★, `10,626` forks, `264` open issues, `archived=False`, pushed `2026-12-07`) | `vulnerabilities_detected` / `update_available` / `recently_active` (**`needs_attention`**) |
| `httpx` `0.28.1` | `completed` | PyPI `200`, OSV `200`, GH `200` | `0.29.0` (`2026-11-26`) | **`0`** | `encode/httpx` (`16,046` ★, `1,713` forks, `227` open issues, `archived=False`, pushed `2026-11-26`) | `no_known_vulnerabilities` / `update_available` / `recently_active` (**`monitor`**) |
| `upkeep-nonexistent-pkg-999999` `1.0.0` | `partial` | PyPI `404` (`failed`), OSV `200`, GH `not_applicable` | `None` | **`0`** | `None` | `no_known_vulnerabilities` / `unknown` / `unknown` (**`incomplete_assessment`**) |

- **Live PostgreSQL persistence (`upkeep_dev`):** `scan_runs=4`, `raw_api_responses=11` (zero fabricated GitHub row for nonexistent pkg), `package_metadata=3`, `vulnerabilities=98`, `repository_health=3`.
- **Real OSV severity breakdown:** `NULL`: **41**, `HIGH`: **34**, `MODERATE`: **17**, `CRITICAL`: **6** — confirms why unknown severity is preserved as `NULL`.
- **Restart persistence:** After restarting Uvicorn, `GET /api/dependencies/00000000-0000-4000-8000-000000000100/scans/latest` returned `200` with scan `cca10127-84a4-4cb3-ada6-46d9ff814428` (`88` vulns, latest `13.0.0`, `14101` stars).
- **Live SQL summary query (`dependency_summary.sql`):** `(4, 0, 2, 2, 0)` (4 total, 0 unscanned, 2 vulnerable, 2 OSV clean, 0 unknown).

#### Real Implementation Mistakes Caught & Fixed (AI Working Log)
1. **Uncommitted M2 state noted:** `git status` showed M2 changes were not yet committed at the start of M3–M6; flagged transparently without committing/pushing automatically.
2. **Test fixture conflict with new partial unique index:** `test_provider_uniqueness_and_check_constraints` tried to insert a second `running` scan for the same dependency and was caught immediately by `uq_scan_runs_one_active_per_dependency`; updated test to reuse the active scan from `_seed_scan()`.
3. **Sandbox outbound TCP vs live server:** Initial Uvicorn process started inside sandbox returned `503` on `/api/health/ready` (unexpectedly double-verifying safe failure handling); restarted with host network access for live PyPI/OSV/GitHub + PostgreSQL scans.

### M7 — Complete Frontend Integration (2026-12-19)

| Check | Command / Verification | Actual Result | Status |
| --- | --- | --- | --- |
| Backend unit tests | `cd backend && .venv/bin/pytest -m "not integration" -v` | **`75 passed, 25 deselected, 1 warning in 3.22s`** (includes nonexistent-package `unknown` regression tests) | Pass |
| PostgreSQL 18 integration tests | `cd backend && .venv/bin/pytest -m "integration and not api" -v` | **`11 passed, 89 deselected, 1 warning in 0.43s`** | Pass |
| API, scan & workspace integration tests | `cd backend && .venv/bin/pytest -m api -v` | **`14 passed, 86 deselected, 1 warning in 5.11s`** (`test_workspace_api.py` covers summary, filters, `UNKNOWN` severity, nonexistent pkg, prod `403`) | Pass |
| Frontend Vitest suite (`4.1.12`) | `npm --prefix frontend test` | **`Test Files 2 passed (2)`, `Tests 11 passed (11)`** in `851ms` (`api.test.ts` 3, `App.test.tsx` 8) | Pass |
| TypeScript + production build | `npm --prefix frontend run build` | Exit `0`; `dist/index.html` `0.48 kB`, CSS `22.92 kB`, JS `343.74 kB` (`791ms`) | Pass |
| Frontend security audits | `npm --prefix frontend audit` & `--omit=dev` | **`found 0 vulnerabilities`** (both full and prod, including `react-router-dom`) | Pass |
| Python security audit (fresh) | `uvx --from pip-audit pip-audit -r backend/requirements.txt` | **0 runtime vulnerabilities**; 1 dev-only finding: `pytest 8.4.2` (`PYSEC-2026-1845`, fix `9.0.3`, deferred) | Info |
| Live browser E2E (all 6 pages + scan + mobile) | `http://localhost:5173` ↔ `http://127.0.0.1:8000` ↔ `upkeep_dev` | Passed: Overview (`4→5` deps), Dependencies, duplicate `pillow 9.0.0` (`409`), register & live scan `click 8.1.7` (`1.6s`, `8.5.1`, `0` vulns, `17,890` ★), `pillow` (`88` vulns, `Unknown` severities), nonexistent pkg (`Not found` / `Unknown`), Security `UNKNOWN` filter (`41` rows), Activity (`5` scans), Settings (`Healthy` / `Connected`, no secrets), mobile `390x844` drawer (`final_step_43.png`); `0` console/unexpected network errors | Pass |
| Live backend failure & recovery | Stop FastAPI → click refresh/Retry → restart FastAPI → Retry | Failure (`final_step_64.png`): `Disconnected` + `Unable to load workspace summary` alert; Recovery (`final_step_70.png`): `Connected` + all `5` deps & scans restored, `0` console/network errors | Pass |

#### Real Catch During M7 Browser Verification
- Initial Vite dev server started inside the sandbox hit `EPERM: operation not permitted, stat '/Users/likithrajh/package.json'` from `browserslist` inside `@vitejs/plugin-react`. Restarting Vite with host filesystem access resolved it cleanly; zero app code changes required.

### M8–M10 — Auth, RBAC, Automation, Logging, Containers & CI/CD Prep (2026-12-19)

| Check | Command / Verification | Actual Result | Status |
| --- | --- | --- | --- |
| Migration `0004_auth_rbac_and_settings` (`upkeep_dev` & `upkeep_test`) | Forward-only `alembic upgrade head && current && check` | `0004_auth_rbac_and_settings (head)`, **`No new upgrade operations detected.`** on both DBs | Pass |
| Backend full pytest suite (`pytest 9.2.0`) | `cd backend && .venv/bin/pytest -q` | **`112 passed, 3 warnings in 9.22s`** (unit + PostgreSQL 18 + API + scan + workspace + auth/RBAC + scheduler/stale recovery + OSV pagination) | Pass |
| Python security audit (runtime + dev) | `pip-audit -r backend/requirements.txt` & `requirements-dev.txt` (isolated temp venv) | **`No known vulnerabilities found`** for **both** runtime and dev (`PYSEC-2026-1845` resolved by `pytest 9.2.0`) | Pass |
| Frontend Vitest suite (`4.1.12`) | `npm --prefix frontend test -- --run` | **`Test Files 2 passed (2)`, `Tests 12 passed (12)`** in `847ms` (incl. login redirect, onboarding, Member read-only UI, CSRF header, logout) | Pass |
| Frontend TypeScript + prod build | `cd frontend && ./node_modules/.bin/tsc -b --noEmit && npm run build` | Exit `0`; `dist/index.html` `0.48 kB`, CSS `24.63 kB`, JS `363.10 kB` (`890ms`) | Pass |
| Frontend security audits | `npm --prefix frontend audit --omit=dev && npm --prefix frontend audit` | **`found 0 vulnerabilities`** (both production and full) | Pass |
| Secret & ignored-env check | `git ls-files` `.env` check + `git check-ignore -v backend/.env .env` | Zero tracked `.env` files; both `backend/.env` and `.env` ignored by `.gitignore:2:.env` | Pass |
| Docker Compose syntax validation | `POSTGRES_PASSWORD=syntax_check_only docker compose config --quiet` | Exit `0` (`compose.yaml syntax OK`) | Pass |
| Live Docker Compose build & boot | `docker compose up --build -d` (`Engine 29.6.1`, `Compose v5.2.0`, `arm64`, `29Gi` free) | `upkeep-postgres-1` healthy (`/var/lib/postgresql`), `upkeep-migrate-1` exit `0` (`0004_auth_rbac_and_settings`, `alembic check` clean), `upkeep-backend-1` healthy (`377MB`, non-root `uid=999`, no `.env`, no `pytest`), `upkeep-frontend-1` (`77MB`, non-root `uid=101`) | Pass |
| Compose routing, SPA & security gates | `curl` against `http://localhost:8080` & `8001` | `/` `200`, nested `/dependencies/<uuid>` `200`, `/api/health` `200`, `/api/health/ready` `200`, unauth `/api/dependencies` `401`, unconfigured OAuth `503`, `/api/internal/scans/run` `403` (missing/bad secret) | Pass |
| OAuth query-string & log leakage check | Canary callback `?code=FAKE_CODE_CANARY_123&state=FAKE_STATE_CANARY_456` + `docker compose logs` | **`ZERO_OAUTH_CANARY_LEAK=OK`**; backend logged `path` only (`--no-access-log`), Nginx logged nothing (`access_log off;`) | Pass |
| Containerized scheduled scan & restart persistence | `seed` profile → `python -m app.cli_scan` → `docker compose restart postgres backend frontend` | Live scan `completed` (`4.92s`, `88` vulns, `13.0.0`, `14,101` ★); **100% persisted** after restarting all 3 containers | Pass |
| Cloud Run `PORT` & AMD64 readiness | `docker run -e PORT=9090 -e APP_ENV=production upkeep-backend` + `docker buildx ls` | `/api/health` `200` on `127.0.0.1:9090`; `desktop-linux*` supports `linux/amd64` + `linux/arm64` | Pass |
| Native PostgreSQL coexistence | `pg_isready -h localhost -p 5432` | `localhost:5432 - accepting connections` (completely unaffected) | Pass |
| Live Google OAuth sign-in | Check `backend/.env` / `.env` keys (values never printed) | `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` not yet configured; verified via mocked tests & callback state-replay tests | Awaiting credentials |
| GitHub Actions CI/CD & GCP deploy | `.github/workflows/{ci,deploy}.yml` | Created (`deploy.yml` guarded by `vars.GCP_DEPLOY_ENABLED == 'true'`); not yet pushed or executed remotely | Prepared, not deployed |

#### Evaluation Matrix (11 Concrete Test Cases — Automated + Live)

| # | Case | Source | Result |
| --- | --- | --- | --- |
| 1 | `pillow 9.0.0` (outdated, heavily vulnerable) | Live M3–M7 scan | `completed`, latest `13.0.0`, **`88` vulns** (`41` NULL severity), `14,101` ★, `needs_attention` |
| 2 | `requests 2.19.0` (outdated, vulnerable) | Live M3–M7 scan | `completed`, latest `2.34.2`, **`10` vulns**, `54,885` ★, `needs_attention` |
| 3 | `httpx 0.28.1` (0 vulns, update available) | Live M3–M7 scan | `completed`, latest `0.29.0`, **`0` vulns**, `16,046` ★, `monitor` |
| 4 | `click 8.1.7` (0 vulns, update available) | Live M7 browser scan | `completed` (`1.6s`), latest `8.5.1`, **`0` vulns**, `17,890` ★ |
| 5 | `upkeep-nonexistent-pkg-999999 1.0.0` *(failure/weak case)* | Live + `test_workspace_api.py` | `partial`, PyPI `404` (`not_found`), OSV `200 {}` → **`security=unknown`**, `vulnerability_count=None` |
| 6 | OSV timeout during scan *(failure case)* | `test_scan_integration.py` | `partial`, PyPI/GH preserved, **`security=unknown`** (never `0`!) |
| 7 | All 3 providers return `503` *(failure case)* | `test_scan_integration.py` | `failed`, zero fabricated rows, `security=unknown` |
| 8 | PyPI package without GitHub URL *(weak metadata case)* | `test_scan_integration.py` | `completed`, GitHub `not_applicable`, `repository_maintenance=unknown` |
| 9 | OSV `next_page_token` overflow (>5 pages) *(failure case)* | `test_scheduler_and_recovery.py` | Fails closed (`invalid_response`) rather than silently truncating advisories |
| 10 | Stale `running` scan vs healthy `running` scan | `test_scheduler_and_recovery.py` | Only stale scan finalized `failed`; healthy active & completed scans untouched |
| 11 | OAuth state replay, CSRF mismatch, Member mutation, cross-org access | `test_auth_rbac.py` | All rejected (`invalid_state`, `403`, `403`, `404`) |

---

## Known Limitations (as of M10.1)

1. Authenticated multi-account browser verification (Account A Admin / B Manager / C Member) requires manual interactive Google sign-in across 3 browser profiles/sessions; all backend & UI behaviors are verified via automated tests.
2. Firebase Hosting strips all cookies except `__session` on Cloud Run rewrites (`DEC-046`) — resolve before GCP deployment by either serving SPA + API on a single Cloud Run origin *(recommended)* or setting `SESSION_COOKIE_NAME=__session` + `Cache-Control: private, no-store`.
3. GCP deployment is prepared (`.github/workflows/deploy.yml`, `docs/deployment.md`) but **not** yet provisioned or deployed.
4. Minor upstream deprecation warnings: `StarletteDeprecationWarning` (`httpx` vs `httpx2`) and two `AuthlibDeprecationWarning` notices (`httpx2` / `joserfc` ahead of Authlib 2.0).
5. Workspace dependency list search/filtering executes in Python after a single batched SQL query (adequate for V1; move into SQL when team lists exceed ~1,000 packages).
6. No automated TTL cleanup job yet for expired `sessions`, consumed `oauth_states`, or old `join_code_attempts`.

### M10.1 — Onboarding, Membership Management, Secure Join Codes & Final Audit (2026-12-20)

| Check | Command / Verification | Actual Result | Status |
| --- | --- | --- | --- |
| Migration `0005_org_join_codes` (native dev/test & Compose) | Forward-only `alembic upgrade head && current && check` | `0005_org_join_codes (head)`, **`No new upgrade operations detected.`** on `upkeep_dev`, `upkeep_test`, AND `upkeep_compose`; existing Compose data preserved (`orgs=2, users=2, deps=1, scans=1, vulns=88`) | Pass |
| Backend full pytest suite (`pytest 9.2.0`) | `cd backend && .venv/bin/pytest -q` | **`117 passed, 3 warnings in 9.61s`** (includes unassigned user, atomic rollback, direct add `409`/`422`/`404`, promote/demote/remove, last-Admin guard, join-code hashing/expiry/revocation/rate-limit/no-log-leak, and 4-thread concurrent race test) | Pass |
| Frontend Vitest suite (`4.1.12`) | `npm --prefix frontend test -- --run` | **`Test Files 2 passed (2)`, `Tests 14 passed (14)`** in `936ms` (incl. 3-option onboarding, join-code redemption, Admin controls with no Admin role option, Manager hidden controls) | Pass |
| Frontend TypeScript + prod build | `cd frontend && ./node_modules/.bin/tsc -b --noEmit && npm run build` | Exit `0`; `dist/index.html` `0.48 kB`, CSS `25.43 kB`, JS `382.32 kB` (`897ms`) | Pass |
| Security audits | `npm audit --omit=dev && npm audit` + `git diff --check` + tracked `.env` check | **`0` npm vulns** (prod & full), clean whitespace, `NO_TRACKED_ENV=OK` (`pip-audit` running/verified separately below) | Pass |
| Docker Compose rebuild & health | `docker compose config --quiet && docker compose up --build -d` | `postgres` healthy, `migrate` exit `0`, `backend` healthy (`uid=999`, `OAUTH_CONFIGURED=True`), `frontend` running (`uid=101`), `/api/health` `200`, `/api/health/ready` `200`, unauth `/api/dependencies` `401`, unauth `/api/orgs/join` `401`, `/api/auth/google/login` `302`, native PG `5432` unaffected | Pass |
| Live multi-account Google OAuth E2E (Accounts A/B/C) | Manual browser verification across 3 Google accounts | **Pending human interactive login** (Google credentials are configured; awaiting user to sign in across 3 browser profiles) | Pending manual |

### M10.2 — Demo Authentication, Assessor Accounts & Pre-Deployment Acceptance (2026-12-20)

| Check | Command / Verification | Actual Result | Status |
| --- | --- | --- | --- |
| Migration `0006_demo_auth_sandbox` (native dev/test & Compose) | Forward-only `alembic upgrade head && current && check` | `0006_demo_auth_sandbox (head)`, **`No new upgrade operations detected.`** on `upkeep_dev`, `upkeep_test`, AND `upkeep_compose` | Pass |
| Backend full pytest suite (`pytest 9.2.0`) | `cd backend && .venv/bin/pytest -q` | **`120 passed, 3 warnings in 11.43s`** (incl. Argon2id, all 7 demo accounts, case-insensitive email, cross-origin login CSRF `403`, CSRF enforcement, Admin/Manager/Member RBAC, cross-sandbox isolation, live disable invalidation, weak-password policy, collision safety, 6-thread concurrent rate-limit test) | Pass |
| Frontend Vitest suite (`4.1.12`) | `npm --prefix frontend test -- --run` | **`Test Files 2 passed (2)`, `Tests 15 passed (15)`** in `955ms` (incl. Demo Access hidden when disabled, error state, login into demo workspace) | Pass |
| Frontend TypeScript + prod build | `cd frontend && ./node_modules/.bin/tsc -b --noEmit && npm run build` | Exit `0`; `dist/index.html` `0.48 kB`, CSS `25.80 kB`, JS `386.82 kB` (`898ms`) | Pass |
| Dependency & secret audits | `pip-audit` (runtime + dev incl. `argon2-cffi`), `npm audit` (prod + full), `git check-ignore -v .env .env.demo backend/.env` | **`0` Python vulns**, **`0` npm vulns**, all 3 env files ignored by `.gitignore` | Pass |
| Live multi-profile demo browser E2E | Manual browser walkthrough (Admin / Manager / Member 1 / Member 4) | **Pending human interactive check** (checklist delivered in M10.2 report) | Pending manual |
