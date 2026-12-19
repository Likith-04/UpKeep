# UPkeep

**UPkeep** is a Team Open-Source Dependency & Security Hub built incrementally for the Progress Software AI Engineering Intern assignment.

V1 delivers an end-to-end dependency monitoring workflow for Python (PyPI) packages, combining data from three independent external providers:

- **PyPI JSON API** — package metadata and upstream repository discovery
- **OSV.dev API** — known security vulnerabilities for the installed version
- **GitHub REST API** — upstream repository activity and maintenance signals

> **Current Status:** `M0 — Project inspection and setup` complete (awaiting Git commit/push confirmation). Application code starts in `M1`.

---

## V1 Scope

### Included in V1
- Register a Python package name and installed version
- Trigger a synchronous backend scan across PyPI, OSV.dev, and GitHub
- Persist **raw provider responses** separately from **normalized application data** in PostgreSQL (Supabase PostgreSQL, managed via Alembic migrations)
- Preserve partial scan results when one or more external providers fail (never treat missing data as clean/healthy)
- Compute transparent, heuristic dependency health indicators
- Display results, provider statuses, and scan history in a React + TypeScript dashboard

### Explicitly Out of Scope for V1
- Authentication, organizations, teams, and RBAC roles
- Scheduled scans, email/Slack alerts, or automated PRs
- AI-generated explanations
- Redis, Kafka, Celery, Kubernetes, microservices, or billing

---

## Planned Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, shadcn/ui (selective), Lucide icons |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy, httpx |
| Database | PostgreSQL (Supabase PostgreSQL) + Alembic migrations |
| Testing | pytest (backend), Vitest + React Testing Library (frontend) |
| Version Control | Git + GitHub (milestone-by-milestone commits) |

---

## Repository Structure

```text
UpKeep/
├── frontend/src/
│   ├── components/
│   ├── pages/
│   ├── services/
│   ├── hooks/
│   ├── types/
│   └── lib/
├── backend/
│   ├── app/
│   │   ├── api/routes/
│   │   ├── core/
│   │   ├── database/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   └── services/providers/
│   ├── tests/
│   └── .env.example
├── database/
│   └── migrations/
├── docs/
│   ├── architecture.md
│   ├── workflow.md
│   └── evaluation.md
├── UPkeep_DECISION_LOG.md
├── .gitignore
└── README.md
```

> Note: The workspace directory is named `UpKeep` on disk; the product name is **UPkeep**.

---

## Development Prerequisites

Verified locally during M0:
- Python `3.12.10` (`pip3` and `uv` available)
- Node.js `v24.13.0` (`npm 11.6.2`)
- Git `2.54.0`
- PostgreSQL client `psql 18.4`

External setup needed before `M2` / live integration checks:
- A PostgreSQL database URL (Supabase PostgreSQL project or local PostgreSQL instance) for `DATABASE_URL`
- Optional: a GitHub Personal Access Token (`GITHUB_TOKEN`, read-only public access) to avoid unauthenticated rate limits (60 req/hr)
- A GitHub remote repository and configured Git identity (`user.name` / `user.email`)

---

## V1 Milestone Roadmap

- [x] **M0** — Project inspection and setup *(current checkpoint)*
- [ ] **M1** — Basic application foundation (Vite React + FastAPI + health check)
- [ ] **M2** — Database foundation (PostgreSQL, SQLAlchemy models, Alembic migrations)
- [ ] **M3** — PyPI integration
- [ ] **M4** — OSV.dev integration
- [ ] **M5** — GitHub REST API integration
- [ ] **M6** — Complete dependency scan workflow & health indicators
- [ ] **M7** — Frontend integration & dashboard
- [ ] **M8** — V1 validation & documentation finalization

---

## Documentation

- [Architecture](docs/architecture.md)
- [Workflow](docs/workflow.md)
- [Evaluation & Test Tracking](docs/evaluation.md)
- [Technical Decision Log](UPkeep_DECISION_LOG.md)
