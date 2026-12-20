# UPkeep AI-Assisted Working Log

Short, grounded log of how AI tooling accelerated development and what real bugs or decisions required human/automated verification.

## Milestones Built Collaboratively
- **M0–M1:** Project scaffold, decision log, FastAPI + React/Vite/Tailwind 4 foundation, live browser failure/recovery verification, controlled `vitest 3.2.7 → 4.1.12` upgrade clearing 3 dev-only advisories (`DEC-016`).
- **M2:** Native PostgreSQL 18.4 setup (replacing Supabase per `DEC-017`), least-privilege roles, cross-DB isolation, SQLAlchemy 2.x + Psycopg 3, Alembic migrations (`0001`, `0002`), canonical PEP 508/PEP 440 identity, `ON DELETE RESTRICT` historical data protection, strict `upkeep_test` safety guard, readiness endpoint.
- **M3–M6:** PyPI, OSV.dev, and SSRF-safe GitHub providers, two-phase DB transactions around HTTP I/O, partial unique scan lock (`0003`), explainable dimension-level health indicators, live scans persisted in PostgreSQL.
- **M7:** 6-route React dashboard (`react-router-dom`), batched `LEFT JOIN LATERAL` workspace APIs (zero N+1), live E2E browser testing across desktop and mobile.
- **M8–M10:** Google OAuth/OIDC (`authlib`), opaque DB sessions + CSRF, Admin/Manager/Member RBAC (`0004`), automated scheduler + stale scan recovery + OSV bounded pagination, structured JSON logging, Dockerfiles + Compose (PG 18 layout), WIF-based CI/CD workflows, and security/deployment docs.
- **M10.1:** Redesigned onboarding (Create / Join / Waiting), strict add-only direct member addition, promote/demote/team-reassign/remove controls with last-Admin protection, 128-bit CSPRNG hashed team join codes (`0005_org_join_codes`) with `SELECT ... FOR UPDATE` concurrency safety and DB-backed rate limiting, plus live Docker rebuild and Firebase Hosting cookie audit.
- **M10.2:** Added restricted assessor Demo Access (`0006_demo_auth_sandbox`, `argon2-cffi`, `demo_credentials`, `demo_login_attempts`, `organizations.is_demo` sandbox isolation, explicit idempotent CLI `cli_demo.py`, conditional LoginPage UI).
- **M10.3:** Fixed GitHub Actions CI failures: switched CI `postgres:18` bootstrap to `postgres` + created least-privilege `upkeep_test_user`/`upkeep_dev_user`, fixed async `findByRole` race in `App.test.tsx`, and verified in an isolated Linux container repro (which also caught a raw Psycopg `.one()` vs `.fetchone()` bug before pushing).

## Real Mistakes Caught & Corrected
1. **Local vs CI PostgreSQL parity (M10.3):** Passing locally didn't guarantee reproducible CI — Docker `POSTGRES_USER` creates a superuser, breaking `test_database_role_is_least_privilege`. Fixed in `.github/workflows/ci.yml` with explicit least-privilege roles and verified locally in Linux `postgres:18`.
2. **Async RTL assertion race (M10.3):** `SettingsPage` loaded members asynchronously after rendering section headers; switched synchronous `getByRole` to `await screen.findByRole` and verified across 5 consecutive runs.
3. **Concurrent rate-limit race caught by 6-thread test (M10.2):** `authenticate_demo_user` initially rolled back the read TX before Argon2id hashing, releasing `pg_advisory_xact_lock` early. Fixed via atomic pre-hash slot reservation (`_reserve_login_attempt`).
2. **Onboarding UX flaw (caught by human manual testing, M10.1):** Second Google user saw only "Create your workspace". Redesigned with 3 clear options + direct addition & Member-only join codes.
2. **Firebase Hosting `__session` cookie stripping (`DEC-046`):** Official docs confirm Firebase Hosting strips all cookies except `__session` on Cloud Run rewrites — documented before tomorrow's GCP deployment so OAuth won't break in production.
3. **OAuth query-string logging:** Added Uvicorn `--no-access-log` and Nginx `$uri`-only logging / `access_log off;` on `/api/auth/google/callback`; verified via canary test (`ZERO_OAUTH_CANARY_LEAK=OK`).
4. **SQLAlchemy `JSONB` null semantics (`DEC-019`):** Fixed with `JSONB(none_as_null=True)` and `jsonb_typeof(...)`.
5. **Alembic `VARCHAR(32)` revision ID & SQLAlchemy 2.x `autobegin` (`DEC-024`):** Shortened IDs and moved test-DB check to separate read-only connection.
6. **Misleading clean status on nonexistent package (`DEC-035`):** Changed empty OSV + PyPI `404` to `unknown` / `None`.
7. **Silent OSV pagination truncation risk:** Added bounded `next_page_token` loop (max 5 pages) failing closed on overflow.
8. **Dev vs runtime dependency split:** Moved `pytest` to `requirements-dev.txt` and upgraded `pytest 8.4.2 → 9.2.0` (`PYSEC-2026-1845` cleared).
