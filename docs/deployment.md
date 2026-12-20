# UPkeep Deployment Guide (Google Cloud — M11 Deployed & WIF CI/CD Verified)

> **Status:** **LIVE** at `https://upkeep-408516373258.asia-south1.run.app` (revision **`upkeep-00003-zp7`**, commit **`2108aa7`** / `2108aa7c16197d55f165a1d21a83fefe670aa41b`).
> **Latest automated WIF deployment:** [GitHub Actions run `50619137963`](https://github.com/Likith-04/UpKeep/actions/runs/50619137963) (`completed | success`, all 12 steps), image `sha256:a1c0cbf47ce01343cd54edacf9f3cc4633e00c3859ca7787a67b7c322bd66dbe`, migration execution `upkeep-migrate-lp2nl`.
> **Latest CI run:** [GitHub Actions run `50617913268`](https://github.com/Likith-04/UpKeep/actions/runs/50617913268) (`completed | success`).

## Target Production Architecture (Single Cloud Run Origin — `DEC-047`, `DEC-050`)

- **Project / Region:** `causal-block-518214-t8` (`UpKeep`) / `asia-south1` (Mumbai)
- **Frontend + Backend:** Single **Google Cloud Run** HTTPS origin serving both the compiled React SPA (`/workspace/frontend/dist`) and FastAPI API (`STATIC_DIR=/workspace/frontend/dist`, `VITE_API_BASE_URL=""`). Zero Firebase Hosting cookie stripping — `upkeep_session` (`HttpOnly; SameSite=Lax; Secure`) and CSRF work natively with no CORS.
- **Database:** **Google Cloud SQL for PostgreSQL 18** Enterprise Edition (`db-f1-micro`, single-zone, no HA, no read replicas, 10 GB SSD), accessed via Cloud Run Unix socket connector (`--set-cloudsql-instances`) — no unrestricted public IP whitelist required.
- **Jobs:**
  - `upkeep-migrate`: Cloud Run Job executing `alembic upgrade head` using a dedicated migration DSN/privileges (never on web replica startup).
  - `upkeep-demo-provision`: One-shot Cloud Run Job executing `python -m app.cli_demo provision --production` reading `DEMO_*_PASSWORD` secrets from Secret Manager (not mounted on the web service).
- **Secrets & Images:** Google Secret Manager + Google Artifact Registry (`asia-south1-docker.pkg.dev/causal-block-518214-t8/upkeep`).
- **Automation:** Google Cloud Scheduler calling `POST /api/internal/scans/run` with `X-Scheduler-Secret`.
- **Observability:** Google Cloud Logging (structured JSON stdout, `--no-access-log` to avoid logging OAuth callback query strings) and Cloud Monitoring alerts.
- **CI/CD:** GitHub Actions using **Workload Identity Federation** (`.github/workflows/deploy.yml`, no long-lived JSON keys, guarded by `vars.GCP_DEPLOY_ENABLED == 'true'`).

## Build Commands

From the repository root:

```bash
# Single-origin production image (local architecture)
docker build -f Dockerfile -t upkeep-prod:local .

# Cross-platform Cloud Run build (from Apple Silicon M4)
docker buildx build --platform linux/amd64 -f Dockerfile \
  -t "asia-south1-docker.pkg.dev/causal-block-518214-t8/upkeep/upkeep:<TAG>" --push .

# Local multi-container Docker Compose stack (unchanged)
docker compose up --build
```

## Local Container Stack (Docker Compose)

- Frontend (same-origin `/api` Nginx proxy): `http://localhost:8080`
- Backend readiness probe: `http://localhost:8001/api/health/ready`
- PostgreSQL 18 volume: mounted at `/var/lib/postgresql` (no host port `5432` binding).

## Exact Provisioning Commands (Run Only After Approval)

```bash
export PROJECT_ID="causal-block-518214-t8"
export REGION="asia-south1"
export REPO="upkeep"
export SQL_INSTANCE="upkeep-pg18"
export DB_NAME="upkeep_prod"
export APP_DB_USER="upkeep_app"
export SERVICE_NAME="upkeep"
export RUNTIME_SA="upkeep-runtime@${PROJECT_ID}.iam.gserviceaccount.com"
export DEPLOY_SA="upkeep-deployer@${PROJECT_ID}.iam.gserviceaccount.com"
export BILLING_ACCOUNT="01F870-9707C0-D77683"

# 1. Enable budget API (only missing API) & create a spend alert
gcloud services enable billingbudgets.googleapis.com --project="${PROJECT_ID}"
gcloud billing budgets create \
  --billing-account="${BILLING_ACCOUNT}" \
  --display-name="UPkeep M11 Budget" \
  --budget-amount=2000INR \
  --threshold-rule=percent=0.5 \
  --threshold-rule=percent=0.9 \
  --threshold-rule=percent=1.0

# 2. Artifact Registry repository
gcloud artifacts repositories create "${REPO}" \
  --repository-format=docker \
  --location="${REGION}" \
  --project="${PROJECT_ID}" \
  --description="UPkeep production container images"

# 3. Cloud SQL PostgreSQL 18 Enterprise (minimal single-zone, no HA, no replicas)
gcloud sql instances create "${SQL_INSTANCE}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --database-version=POSTGRES_18 \
  --edition=ENTERPRISE \
  --tier=db-f1-micro \
  --storage-type=SSD \
  --storage-size=10GB \
  --availability-type=zonal \
  --backup-start-time=02:00 \
  --retained-backups-count=7 \
  --no-assign-ip=false

# Note: keep Authorized Networks empty so only Cloud SQL Auth Proxy / Cloud Run connector
# (IAM-authenticated) can connect. Create DB & least-privilege roles via Cloud SQL Auth Proxy:
gcloud sql databases create "${DB_NAME}" --instance="${SQL_INSTANCE}" --project="${PROJECT_ID}"
# Connect via cloud-sql-proxy and run SQL to create:
#   - upkeep_migrator (LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT, owns schema)
#   - upkeep_app      (LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT, DML only)
#   - REVOKE ALL ON DATABASE upkeep_prod FROM PUBLIC;

# 4. Dedicated least-privilege runtime service account
gcloud iam service-accounts create upkeep-runtime \
  --display-name="UPkeep Cloud Run Runtime" --project="${PROJECT_ID}"
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${RUNTIME_SA}" --role="roles/cloudsql.client"
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${RUNTIME_SA}" --role="roles/logging.logWriter"

# 5. Secret Manager secrets (populate values via stdin, never command-line args or Git)
for S in DATABASE_URL MIGRATION_DATABASE_URL GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET SESSION_SECRET SCHEDULER_SECRET; do
  gcloud secrets create "${S}" --replication-policy="automatic" --project="${PROJECT_ID}"
done
# Grant runtime SA accessor ONLY to web-service secrets:
for S in DATABASE_URL GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET SESSION_SECRET SCHEDULER_SECRET; do
  gcloud secrets add-iam-policy-binding "${S}" \
    --member="serviceAccount:${RUNTIME_SA}" --role="roles/secretmanager.secretAccessor" \
    --project="${PROJECT_ID}"
done
# Optional: create GITHUB_TOKEN secret if raising GitHub REST rate limits (60 -> 5,000 req/hr).
# Separate demo provisioning secrets (mounted ONLY on upkeep-demo-provision job, NOT web service):
#   DEMO_ADMIN_PASSWORD, DEMO_MANAGER_PASSWORD, DEMO_MEMBER1_PASSWORD .. DEMO_MEMBER5_PASSWORD

# 6. Build & push linux/amd64 image
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/upkeep:initial"
docker buildx build --platform linux/amd64 -f Dockerfile -t "${IMAGE}" --push .

# 7. Migration Cloud Run Job
gcloud run jobs create upkeep-migrate \
  --image="${IMAGE}" --region="${REGION}" --project="${PROJECT_ID}" \
  --service-account="${RUNTIME_SA}" \
  --set-cloudsql-instances="${PROJECT_ID}:${REGION}:${SQL_INSTANCE}" \
  --set-secrets="DATABASE_URL=MIGRATION_DATABASE_URL:latest" \
  --command="alembic" --args="upgrade,head" \
  --max-retries=0 --task-timeout=300
gcloud run jobs execute upkeep-migrate --region="${REGION}" --project="${PROJECT_ID}" --wait

# 8. Initial Cloud Run service deploy (capture issued https://*.run.app URL)
gcloud run deploy "${SERVICE_NAME}" \
  --image="${IMAGE}" --region="${REGION}" --project="${PROJECT_ID}" \
  --service-account="${RUNTIME_SA}" \
  --set-cloudsql-instances="${PROJECT_ID}:${REGION}:${SQL_INSTANCE}" \
  --cpu=1 --memory=1Gi --concurrency=10 --min-instances=0 --max-instances=3 --port=8080 \
  --set-env-vars="APP_ENV=production,DB_POOL_SIZE=3,DB_MAX_OVERFLOW=2,STATIC_DIR=/workspace/frontend/dist,DEMO_LOGIN_ENABLED=false" \
  --set-secrets="DATABASE_URL=DATABASE_URL:latest,GOOGLE_CLIENT_ID=GOOGLE_CLIENT_ID:latest,GOOGLE_CLIENT_SECRET=GOOGLE_CLIENT_SECRET:latest,SESSION_SECRET=SESSION_SECRET:latest,SCHEDULER_SECRET=SCHEDULER_SECRET:latest" \
  --allow-unauthenticated

# 9. Update service with issued PUBLIC_ORIGIN & add <PUBLIC_ORIGIN>/api/auth/google/callback
#    to Google OAuth 2.0 Client Authorized Redirect URIs:
PUBLIC_ORIGIN="$(gcloud run services describe "${SERVICE_NAME}" --region="${REGION}" --project="${PROJECT_ID}" --format='value(status.url)')"
gcloud run services update "${SERVICE_NAME}" --region="${REGION}" --project="${PROJECT_ID}" \
  --update-env-vars="FRONTEND_URL=${PUBLIC_ORIGIN},GOOGLE_REDIRECT_URI=${PUBLIC_ORIGIN}/api/auth/google/callback,BACKEND_CORS_ORIGINS=${PUBLIC_ORIGIN}"

# 10. Optional: Cloud Scheduler (automated scans every 24h)
gcloud scheduler jobs create http upkeep-scheduled-scans \
  --location="${REGION}" --project="${PROJECT_ID}" \
  --schedule="0 3 * * *" \
  --uri="${PUBLIC_ORIGIN}/api/internal/scans/run" \
  --http-method=POST \
  --headers="X-Scheduler-Secret=<FROM_SECRET_MANAGER>"
```

## Rollback Procedure

```bash
# List recent revisions and shift 100% traffic back instantly
gcloud run revisions list --service=upkeep --region=asia-south1 --project=causal-block-518214-t8
gcloud run services update-traffic upkeep --region=asia-south1 --project=causal-block-518214-t8 \
  --to-revisions=<PREVIOUS_REVISION>=100
```

## Cloud SQL Connection & Pooling Rules

- `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2` per container, `max-instances=3` → peak app connections = **`3 × 5 = 15`** (well within `db-f1-micro`'s connection limit, leaving headroom for migrations and admin tasks).
- **Memory note (Argon2id):** `demo_auth_service.py` uses `PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)` (~64 MiB per concurrent demo login). `512Mi` with `--concurrency=20` handles light assessment traffic; bump to `1Gi` if expecting >4 simultaneous demo logins.

## Estimated Costs (`asia-south1`, USD & approx. INR @ ₹85/USD)

> Estimates drawn from GCP published Enterprise pricing and prior inspection. Actual charges draw from the `₹27,732.38` 90-day Free Trial credit. Verify final values in the GCP Pricing Calculator after provisioning.

| Resource | Sizing | 7-Day Est. | 14-Day Est. | Monthly Est. |
| --- | --- | --- | --- | --- |
| Cloud SQL (`POSTGRES_18`, Enterprise) | `db-f1-micro` zonal, 10 GB SSD, 7 backups | ~\$3.00–\$4.20 | ~\$6.00–\$8.50 | ~\$13–\$18 (~₹1,105–₹1,530) |
| Cloud Run (`upkeep` + jobs) | 1 vCPU, 512 MiB, min 0 / max 3 (low traffic) | ~\$0.00–\$0.25 | ~\$0.00–\$0.50 | ~\$0–\$2 (free tier covers light use) |
| Artifact Registry | <1 GB images | ~\$0.00 | ~\$0.00 | ~\$0.00–\$0.10 |
| Secret Manager | 6–13 active secrets | ~\$0.00–\$0.15 | ~\$0.00–\$0.30 | ~\$0.06–\$0.78 |
| Cloud Scheduler | 1 daily job | \$0.00 | \$0.00 | \$0.00 (3 jobs/mo free) |
| Cloud Logging / Monitoring | <50 GiB/mo free ingestion | \$0.00 | \$0.00 | \$0.00 |
| **Estimated Total** | | **~\$3.00–\$4.60** (~₹255–₹390) | **~\$6.00–\$9.30** (~₹510–₹790) | **~\$13–\$21** (~₹1,105–₹1,785) |

*Note: Adding `1Gi` RAM on Cloud Run barely affects assessment cost at `min-instances=0` (free tier covers light request-seconds). Cloud SQL `db-f1-micro` is >85% of the total cost.*

## After the Assessment Window

1. Set `DEMO_LOGIN_ENABLED=false` on the Cloud Run service (and GitHub repo var).
2. Run the demo disable command via Cloud Run Job (`python -m app.cli_demo disable`).
3. If no longer needed, delete the Cloud SQL instance (or stop it) to stop hourly compute billing.

## GitHub Actions Required Variables & Secrets (WIF)

- **Variables:** `GCP_DEPLOY_ENABLED` (`true` to enable), `GCP_PROJECT_ID`, `GCP_REGION`, `ARTIFACT_REPO`, `CLOUD_RUN_SERVICE`, `MIGRATION_JOB`, `CLOUD_SQL_INSTANCE`, `RUNTIME_SERVICE_ACCOUNT`, `PUBLIC_ORIGIN`, `DEMO_LOGIN_ENABLED`, `HAS_GITHUB_TOKEN_SECRET`.
- **Secrets:** `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_DEPLOY_SERVICE_ACCOUNT`.

## Scaling Assumptions (~3,000 Users) & Bottlenecks

Assumptions: ~3,000 registered users, ~150–300 DAU, ~100 orgs / 300 teams, ~15,000 monitored dependencies scanned once every 24h. At that scale, upgrade Cloud SQL from `db-f1-micro` to `db-g1-small` (or `db-custom-1-3840`), raise `max-instances` to 10 (`10 × 5 = 50` connections), and consider:
1. GitHub REST rate limits (5,000 req/hr with PAT) — stagger schedules and cache unchanged repo metadata.
2. Synchronous manual scans — move bulk scans to Cloud Tasks if needed.
3. In-Python dependency list filters — push filters into SQL `WHERE` clauses above ~1,000 deps/team.
4. Periodic cleanup of expired `sessions` and `oauth_states`.
