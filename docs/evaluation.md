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

### M1–M8
*Not started yet. Entries will be added as each milestone is implemented and tested.*

---

## Known Limitations (as of M0)

1. No application code, database schema, or API integrations exist yet (scheduled for M1–M6).
2. Git `user.name` and `user.email` are not currently configured in this environment, so local commits require identity configuration first.
3. No GitHub remote repository URL (`origin`) is configured yet.
4. No PostgreSQL/Supabase `DATABASE_URL` or optional `GITHUB_TOKEN` has been configured yet (needed starting in M2 / live integration checks).
