# UPkeep AI-Assisted Working Log

Short, grounded log of how AI tooling accelerated development and what real bugs or decisions required human/automated verification.

## Milestones Built Collaboratively
- **M0–M1:** Project scaffold, decision log, FastAPI + React/Vite/Tailwind 4 foundation, live browser failure/recovery verification, controlled `vitest 3.2.7 → 4.1.12` upgrade clearing 3 dev-only advisories (`DEC-016`).
- **M2:** Native PostgreSQL 18.4 setup (replacing Supabase per `DEC-017`), least-privilege roles, cross-DB isolation, SQLAlchemy 2.x + Psycopg 3, Alembic migrations (`0001`, `0002`), canonical PEP 508/PEP 440 identity, `ON DELETE RESTRICT` historical data protection, strict `upkeep_test` safety guard, readiness endpoint.
- **M3–M6:** PyPI, OSV.dev, and SSRF-safe GitHub providers, two-phase DB transactions around HTTP I/O, partial unique scan lock (`0003`), explainable dimension-level health indicators, live scans persisted in PostgreSQL.
- **M7:** 6-route React dashboard (`react-router-dom`), batched `LEFT JOIN LATERAL` workspace APIs (zero N+1), live E2E browser testing across desktop and mobile.
- **M8–M10:** Google OAuth/OIDC (`authlib`), opaque DB sessions + CSRF, Admin/Manager/Member RBAC (`0004`), automated scheduler + stale scan recovery + OSV bounded pagination, structured JSON logging, Dockerfiles + Compose (PG 18 layout), WIF-based CI/CD workflows, and security/deployment docs.

## Real Mistakes Caught & Corrected
1. **SQLAlchemy `JSONB` null semantics (`DEC-019`):** Python `None` serialized as `'null'::jsonb`, bypassing SQL `IS NOT NULL`. Caught by real PostgreSQL integration tests; fixed with `JSONB(none_as_null=True)` and `jsonb_typeof(...)`.
2. **Alembic `VARCHAR(32)` revision ID & SQLAlchemy 2.x `autobegin` (`DEC-024`):** Caught during migration verification; shortened revision ID and moved `verify_connected_test_database()` onto a separate read-only connection.
3. **Misleading clean status on nonexistent package (`DEC-035`):** PyPI `404` + OSV `200 {}` initially produced `no_known_vulnerabilities`. Caught during live testing; fixed to report `unknown` / `None` unless PyPI confirms package existence or real advisories are returned.
4. **Silent OSV pagination truncation risk:** Added bounded `next_page_token` loop (max 5 pages) that fails closed (`invalid_response`) rather than returning incomplete vulnerability counts.
5. **Dev vs runtime dependency separation:** Split `pytest` out of `backend/requirements.txt` into `requirements-dev.txt` and upgraded `pytest 8.4.2 → 9.2.0` to resolve `PYSEC-2026-1845`.
6. **Sandbox filesystem/socket limits:** Detected `vitest`/`browserslist` `EPERM` on `~/package.json` and Docker Desktop daemon stopped; reported honestly rather than fabricating results.
