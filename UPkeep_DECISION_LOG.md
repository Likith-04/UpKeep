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
