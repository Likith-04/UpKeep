# UPkeep Deployment Guide (Google Cloud Target Architecture)

> **Status:** Prepared, **not deployed**. No Google Cloud resources have been provisioned yet.

## Target Production Architecture (M11 — Single Cloud Run Origin per `DEC-047`)

- **Frontend + Backend:** Single **Google Cloud Run** HTTPS origin serving both the built React SPA (`frontend/dist`) and FastAPI API (no Firebase Hosting cookie stripping — `upkeep_session` `HttpOnly; SameSite=Lax; Secure` works natively with zero CORS issues!).
- **Database:** **Google Cloud SQL for PostgreSQL 18** via Unix socket connector (`--set-cloudsql-instances`).
- **Jobs:** Dedicated Cloud Run Jobs for `alembic upgrade head` (migration job) and `python -m app.cli_demo provision --production` (assessor demo provisioning reading secrets from Secret Manager).
- **Secrets & Automation:** Google Secret Manager, Artifact Registry, Cloud Scheduler (`X-Scheduler-Secret`), Cloud Logging, GitHub Actions WIF (`deploy.yml`).
- **After the 14-day assessment:** Set `DEMO_LOGIN_ENABLED=false` and run the demo `disable` job.
- **Note:** No GCP resources have been provisioned yet; `.github/workflows/deploy.yml` remains guarded until `vars.GCP_DEPLOY_ENABLED == 'true'`.
- **Database:** Google Cloud SQL for PostgreSQL 18 (managed backups, private/connector access).
- **Images:** Google Artifact Registry.
- **Secrets:** Google Secret Manager (never baked into images or Git).
- **Migrations:** Dedicated Cloud Run Job running `alembic upgrade head` (never on every replica startup).
- **Automation:** Google Cloud Scheduler calling `POST /api/internal/scans/run` with `X-Scheduler-Secret`.
- **Observability:** Google Cloud Logging (stdout structured JSON) and Cloud Monitoring alerts.
- **CI/CD:** GitHub Actions using **Workload Identity Federation** (no long-lived JSON keys).

## Build Commands

From the repository root (note Apple Silicon Macs must build `linux/amd64` for Cloud Run):

```bash
# Local / native architecture build
docker build -f backend/Dockerfile -t upkeep-backend .
docker build -f frontend/Dockerfile -t upkeep-frontend .

# Cross-platform Cloud Run build (from Apple Silicon M4)
docker buildx build --platform linux/amd64 -f backend/Dockerfile \
  -t "${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/upkeep-backend:${TAG}" --push .
```

## Local Container Stack (Docker Compose)

```bash
cp .env.example .env
# Edit .env with local-only random passwords/secrets (never commit .env)
docker compose up --build
```

- Frontend (with same-origin `/api` Nginx proxy): `http://localhost:8080`
- Backend readiness probe: `http://localhost:8001/api/health/ready`
- PostgreSQL 18 volume: mounted at `/var/lib/postgresql` (official PG 18 layout). No host port `5432` is bound so it never collides with native macOS PostgreSQL.
- Optional seed profile: `docker compose --profile seed run --rm seed`.

## Required Secret Manager Entries & GitHub Variables

**Secret Manager secrets:**
- `DATABASE_URL` (Cloud SQL PostgreSQL 18 DSN using dedicated non-superuser role)
- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `SESSION_SECRET` (random 32+ bytes)
- `SCHEDULER_SECRET` (random 32+ bytes)
- `GITHUB_TOKEN` (optional, raises GitHub REST rate limits)

**GitHub Actions repository variables (set before enabling `.github/workflows/deploy.yml`):**
- `GCP_DEPLOY_ENABLED` (`true` to unlock guarded workflow)
- `GCP_PROJECT_ID`, `GCP_REGION`, `ARTIFACT_REPO`, `CLOUD_RUN_SERVICE`, `MIGRATION_JOB`, `CLOUD_SQL_INSTANCE`, `FIREBASE_PROJECT_ID`, `API_PUBLIC_URL`

**GitHub Actions secrets (WIF):**
- `GCP_WORKLOAD_IDENTITY_PROVIDER`
- `GCP_DEPLOY_SERVICE_ACCOUNT`

## Cloud SQL Connection & Pooling Rules

- Connect Cloud Run to Cloud SQL via Cloud Run's built-in `--set-cloudsql-instances` Unix socket connector (no public IP whitelist required).
- Keep application pool limits conservative: e.g., `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2` per container. With `max-instances=10`, peak total connections = `10 × 5 = 50`, well under `db-f1-micro`/`db-g1-small` connection ceilings.
- Execute Alembic migrations as a **single** Cloud Run Job before deploying a new revision.

## Scaling Assumptions (~3,000 Users) & Provisional Monthly Cost

Assumptions: ~3,000 registered users, ~150–300 DAU, ~100 orgs / 300 teams, ~15,000 monitored dependencies scanned once every 24h (batched via Cloud Scheduler).

| Service | Provisional Sizing | Est. Monthly Cost (USD) |
| --- | --- | --- |
| Firebase Hosting | Free/Spark tier (<10 GB bandwidth) | \$0–\$2 |
| Cloud Run (FastAPI) | 1 vCPU, 512 MiB, min 0 / max 10 instances | \$5–\$20 |
| Cloud SQL (PostgreSQL 18) | `db-f1-micro` (assessment) / `db-g1-small` (3k users), 10–20 GB SSD | \$12–\$35 |
| Artifact Registry | <2 GB container images | \$0–\$1 |
| Secret Manager | 6 active secrets | \$0–\$1 |
| Cloud Scheduler | 1 hourly trigger job | \$0 (first 3 jobs free) |
| Cloud Logging / Monitoring | Within free 50 GiB/mo ingestion | \$0–\$5 |
| **Estimated Total** | *Provisional estimate — verify in GCP Pricing Calculator* | **~\$17–\$64 / mo** |

### Bottlenecks & Next Scaling Steps
1. **GitHub REST rate limit (5,000 req/hr with token):** Cache unchanged repo metadata or stagger scan intervals across orgs.
2. **Synchronous manual scans:** Already threadpool-isolated with short DB transactions; move to Cloud Tasks if users trigger large bulk scans.
3. **In-Python dependency list filtering:** Push search/status filters into SQL `WHERE` clauses once a single team exceeds ~1,000 dependencies.
4. **PostgreSQL `oauth_states` / expired `sessions` cleanup:** Schedule a lightweight periodic DELETE job.
