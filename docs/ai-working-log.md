# UPkeep AI-Assisted Working Log

Short, grounded log of how AI tooling accelerated development and what real bugs or decisions required human/automated verification.

## Milestones Built Collaboratively
- **M0–M1:** Project scaffold, decision log, FastAPI + React/Vite/Tailwind 4 foundation, live browser failure/recovery verification, controlled `vitest 3.2.7 → 4.1.12` upgrade clearing 3 dev-only advisories (`DEC-016`).
- **M2:** Native PostgreSQL 18.4 setup (replacing Supabase per `DEC-017`), least-privilege roles, cross-DB isolation, SQLAlchemy 2.x + Psycopg 3, Alembic migrations (`0001`, `0002`), canonical PEP 508/PEP 440 identity, `ON DELETE RESTRICT` historical protection, strict `upkeep_test` safety guard, readiness endpoint.
- **M3–M6:** PyPI, OSV.dev, and SSRF-safe GitHub providers, two-phase DB transactions around HTTP I/O, partial unique scan lock (`0003`), explainable dimension-level health indicators, live scans persisted in PostgreSQL.
- **M7:** 6-route React dashboard (`react-router-dom`), batched `LEFT JOIN LATERAL` workspace APIs (zero N+1), live E2E browser testing across desktop and mobile.
- **M8–M10:** Google OAuth/OIDC (`authlib`), opaque DB sessions + CSRF, Admin/Manager/Member RBAC (`0004`), automated scheduler + stale scan recovery + OSV bounded pagination, structured JSON logging, Dockerfiles + Compose (PG 18 layout), WIF-based CI/CD workflows, and docs.
- **M10.1:** Redesigned onboarding (Create / Join / Waiting), strict add-only direct member addition, promote/demote/reassign/remove controls with last-Admin protection, 128-bit CSPRNG hashed team join codes (`0005_org_join_codes`) with `SELECT ... FOR UPDATE` and DB-backed rate limiting.
- **M10.2:** Restricted assessor Demo Access (`0006_demo_auth_sandbox`, `argon2-cffi`, `demo_credentials`, `demo_login_attempts`, `organizations.is_demo` sandbox isolation, idempotent `cli_demo.py`, conditional LoginPage UI).
- **M10.3:** Fixed GitHub Actions CI failures: explicit least-privilege `postgres:18` bootstrap roles in `ci.yml`, async `findByRole` stabilization in `App.test.tsx`, verified in an isolated Linux container repro.
- **M11:** Single-origin 3-stage `Dockerfile` + FastAPI SPA serving (`DEC-050`), live Cloud Run (`1Gi`, concurrency `10`, `min=0`, `max=3`) + Cloud SQL PG 18 (`db-f1-micro`, empty Authorized Networks) + Secret Manager + Cloud Scheduler + Monitoring + WIF + ₹2,000 budget (`DEC-051`).

## Real Mistakes Caught & Corrected
1. **Local vs CI PostgreSQL parity (M10.3):** Docker `POSTGRES_USER` creates a superuser, breaking `test_database_role_is_least_privilege`. Fixed in `.github/workflows/ci.yml` with explicit least-privilege roles and verified in Linux `postgres:18`.
2. **Async RTL assertion race (M10.3):** `SettingsPage` loaded members asynchronously after rendering headers; switched `getByRole` to `await screen.findByRole` and verified across 5 runs.
3. **Thread-unsafe test mock (M11):** `patch.object` inside worker threads in `test_demo_auth.py` caused an intermittent `6 <= 5` race; moved outside `ThreadPoolExecutor`.
4. **Concurrent rate-limit race (M10.2):** `authenticate_demo_user` released `pg_advisory_xact_lock` early before Argon2id hashing. Fixed via atomic pre-hash slot reservation (`_reserve_login_attempt`).
5. **Onboarding UX flaw (human testing, M10.1):** Second Google user saw only "Create your workspace". Redesigned with Create / Join / Waiting + direct addition & Member-only join codes.
6. **Firebase Hosting `__session` cookie stripping (`DEC-046`–`DEC-047`):** Switched to a single Cloud Run HTTPS origin serving both SPA and API so `HttpOnly; SameSite=Lax; Secure` cookies work natively.
7. **Missing production env vars in `deploy.yml` (M11):** Added `FRONTEND_URL`, `GOOGLE_REDIRECT_URI`, `BACKEND_CORS_ORIGINS`, `DEMO_LOGIN_ENABLED`, and optional `GITHUB_TOKEN` wiring before deployment.
8. **Missing session revocation on password rotation (M11):** `rotate_demo_passwords` did not revoke existing active sessions; added explicit `sessions.revoked_at = NOW()` revocation during production password rotation.
9. **OAuth query-string logging:** Added Uvicorn `--no-access-log` and Nginx `access_log off;` on `/api/auth/google/callback`; verified via canary test (`ZERO_OAUTH_CANARY_LEAK=OK`).
10. **SQLAlchemy `JSONB` null semantics (`DEC-019`) & nonexistent package status (`DEC-035`):** Fixed with `JSONB(none_as_null=True)` and mapping empty OSV + PyPI `404` to `unknown` / `None`.
