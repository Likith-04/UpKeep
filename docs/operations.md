# UPkeep Operations Runbook

## Structured Logging & Correlation

- FastAPI emits **single-line JSON logs to `stdout`** via `StructuredJsonFormatter` (`backend/app/core/logging_config.py`), ready for Docker logs and Google Cloud Logging.
- Every HTTP response includes an `X-Request-ID` header (reuses inbound `X-Request-ID` if provided, otherwise generates a UUIDv4).
- Sensitive keys (`password`, `secret`, `token`, `cookie`, `authorization`, `database_url`, `client_secret`, `csrf_token`) are automatically redacted as `[REDACTED]`.
- Key events emitted: `http.request`, `http.unhandled_exception`, `health.db_unavailable`, `auth.login_started`, `auth.login_succeeded`, `auth.invalid_state`, `auth.verification_failed`, `auth.csrf_rejected`, `auth.logout`, `authz.denied`, `org.created`, `org.member_assigned`, `dependency.registered`, `scan.completed`, `scan.stale_recovered`, `scheduler.batch_finished`, `scheduler.unauthorized`.

## Automated Scanning & Stale Scan Recovery

### Local CLI Execution
```bash
cd backend
.venv/bin/python -m app.cli_scan
```

### Protected Internal HTTP Endpoint (for Cloud Scheduler)
```bash
curl -X POST http://localhost:8000/api/internal/scans/run \
  -H "X-Scheduler-Secret: <YOUR_SCHEDULER_SECRET>"
```
- Fails closed with HTTP `503` when `SCHEDULER_SECRET` is unset.
- Returns HTTP `403` when the header is missing or fails `hmac.compare_digest`.
- Automatically recovers orphaned `pending`/`running` scans older than `SCAN_STALE_TIMEOUT_MINUTES` (default `10`) as `failed` **before** selecting due dependencies. Healthy active scans and completed scans are never modified.
- Respects each organization's `scan_interval_hours` (default `24`, editable by Admins in Settings), `SCHEDULER_BATCH_SIZE` (default `10`), and `SCHEDULER_MAX_RUNTIME_SECONDS` (default `120`).

## Manual Google OAuth Setup & Assessor Onboarding

1. In Google Cloud Console → **APIs & Services → Credentials**, create an **OAuth 2.0 Client ID** (Web application).
2. Add Authorized redirect URI:
   - Local backend: `http://localhost:8000/api/auth/google/callback`
   - Local Compose (Nginx proxy): `http://localhost:8080/api/auth/google/callback`
   - Production: `https://<your-cloud-run-or-domain>/api/auth/google/callback`
3. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, and `FRONTEND_URL` in `backend/.env` (or Secret Manager in production).
4. Have each user/assessor click **Continue with Google** once so their verified Google identity (`sub`, `email`) is created in the `users` table.
5. Assign roles (`admin`, `manager`, `member`) either via the Admin UI (**Settings → Teams & member access**) or the local CLI helper (no hardcoded credentials or HTTP bypass routes exist):

```bash
cd backend
.venv/bin/python -m app.cli_assessor \
  --email assessor@example.com \
  --org-slug local-workspace \
  --team-slug default \
  --role member
```

## Demo Assessor Sandbox Provisioning & Lifecycle (M10.2)

Demo authentication is disabled by default (`DEMO_LOGIN_ENABLED=false`). Provisioning is **explicit and idempotent** — it never runs automatically on app startup, never resets existing passwords, and never commits plaintext passwords.

```bash
# Copy template to gitignored .env.demo and fill in passwords (never commit .env.demo!)
cp .env.demo.example .env.demo

# Provision UPkeep Demo Engineering (2 teams, 7 accounts, 6 dependencies)
cd backend && .venv/bin/python -m app.cli_demo provision --env-file ../.env.demo --expires-days 30
# Add --scan to run real PyPI/OSV/GitHub scans, or --production to enforce strict >=12-char passwords

# Explicit password rotation / disable / enable / safe status inspection
.venv/bin/python -m app.cli_demo rotate-passwords --env-file ../.env.demo --expires-days 30
.venv/bin/python -m app.cli_demo disable
.venv/bin/python -m app.cli_demo enable --expires-days 30
.venv/bin/python -m app.cli_demo status
```

To turn off demo access completely after the 14-day assessment window: set `DEMO_LOGIN_ENABLED=false` (immediately invalidates existing demo sessions) and run `python -m app.cli_demo disable`.

## Onboarding, Membership & Join-Code Operations (M10.1)

1. **New user (unassigned):** After clicking **Continue with Google**, a user with no organization lands on `/onboarding` with three options: **Create an Organization**, **Join an Organization** (via team join code), or **Waiting for an Administrator** (displays their email with **Copy email** and **Refresh membership**).
2. **Direct member addition (Admin):** **Settings → Teams & member access → Add registered user by email**. Choose **Member** or **Manager** and a team. The user must have signed in with Google at least once. Attempting to add an existing org member returns `409` (use the table controls instead).
3. **Promote, demote, reassign, or remove (Admin):** Use **Promote to Manager / Demote to Member**, click team pills to reassign teams, or click **Remove** (requires explicit confirmation). Removed users lose access immediately; global account, other orgs, dependencies, and scan history remain intact. Admin accounts and the last Admin cannot be removed/demoted via this endpoint.
4. **Team-specific join codes (Admin):** **Settings → Team join codes**. Pick a team, expiry (default `168h` / 7 days), and max uses (default `20`). Copy the generated `UPK-...` code **immediately** and share it manually (WhatsApp, Slack, or email — no email is sent). Plaintext codes are never shown again; use **Revoke** or **Replace** if a code is lost or leaked. Join codes grant **Member** access only.
5. **Multi-workspace users:** Use the sidebar **Workspace** dropdown to switch org/team (stale data is cleared automatically), or click **+ Join / create** to add another workspace.

## Troubleshooting

| Symptom | Cause | Action |
| --- | --- | --- |
| `GET /api/health` is `200`, `/api/health/ready` is `503` | PostgreSQL stopped or invalid `DATABASE_URL` | Check `pg_isready -h localhost -p 5432` and `backend/.env` keys (never print passwords). |
| `GET /api/auth/google/login` returns `503` | Google OAuth env vars not configured | Configure `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env` / Secret Manager. |
| `403 Invalid or missing CSRF token` on POST/PATCH | Stale browser tab or missing `X-CSRF-Token` | Refresh page so `/api/auth/me` restores the in-memory CSRF token. |
| `409 A scan is already in progress` | Active `running` scan or crashed worker | Wait for completion or run `python -m app.cli_scan` after `SCAN_STALE_TIMEOUT_MINUTES` to trigger stale recovery. |
| `docker compose up` says daemon unreachable | Docker Desktop not started | Start Docker Desktop on macOS, then retry `docker compose up --build`. |
| Alembic `Target database is not up to date` | Unapplied migration | Run `cd backend && .venv/bin/alembic upgrade head` (forward-only on `upkeep_dev`). |
