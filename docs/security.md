# UPkeep Security Architecture & Permission Matrix

## RBAC Permission Matrix

All permissions are enforced on the **FastAPI backend** (`backend/app/api/deps.py` and `backend/app/api/routes/*.py`). Frontend visibility changes are UX only.

| Action / Endpoint | Unauthenticated | Member | Manager | Admin |
| --- | :---: | :---: | :---: | :---: |
| `GET /api/health`, `/api/health/ready` | ✅ | ✅ | ✅ | ✅ |
| `GET /api/auth/me` | `401` | ✅ | ✅ | ✅ |
| `POST /api/auth/logout` *(CSRF)* | `401` | ✅ | ✅ | ✅ |
| `POST /api/orgs` (create new org + team, becomes Admin) *(CSRF)* | `401` | ✅ | ✅ | ✅ |
| `POST /api/orgs/join` (redeem team join code as Member only) *(CSRF)* | `401` | ✅ *(idempotent if same team)* | `409` if different team *(no demotion)* | ✅ *(no demotion)* |
| `POST /api/orgs/active` (switch to authorized org/team) *(CSRF)* | `401` | Assigned only | Assigned only | Any org team |
| `GET /api/workspace/{summary,security,activity}` | `401` | Active team | Active team | Active team |
| `GET /api/dependencies`, `/{id}`, `/{id}/scans*` | `401` | Active team | Active team | Active team |
| `POST /api/dependencies` *(CSRF)* | `401` | `403` | Assigned team | Any org team |
| `POST /api/dependencies/{id}/scans` *(CSRF)* | `401` | `403` | Assigned team | Any org team |
| `GET /api/orgs/{org_id}/teams` | `401` | Assigned only | Assigned only | All org teams |
| `POST /api/orgs/{org_id}/teams` *(CSRF)* | `401` | `403` | `403` | ✅ |
| `GET /api/orgs/{org_id}/members` | `401` | `403` | `403` | ✅ |
| `POST /api/orgs/{org_id}/members` (add new Member/Manager only) *(CSRF)* | `401` | `403` | `403` | ✅ (`409` dup, `422` admin) |
| `PATCH /api/orgs/{org_id}/members/{user_id}` (promote/demote/teams) *(CSRF)* | `401` | `403` | `403` | ✅ (non-Admin only) |
| `DELETE /api/orgs/{org_id}/members/{user_id}` (remove non-Admin) *(CSRF)* | `401` | `403` | `403` | ✅ (last Admin protected) |
| `GET/POST/DELETE /api/orgs/{org_id}/join-codes*` *(CSRF on mutating)* | `401` | `403` | `403` | ✅ |
| `PATCH /api/orgs/{org_id}/settings` *(CSRF)* | `401` | `403` | `403` | ✅ |
| `POST /api/internal/scans/run` | `X-Scheduler-Secret` (`503` unset / `403` invalid) | — | — | — |

Unassigned users (`0` memberships) receive `200` on `/api/auth/me` (own identity only), can create an org or redeem a join code, and receive **`403`** on all dependency/scan/workspace routes and **`404`** on organization routes.

Cross-organization or unassigned-team resource lookups return **`404`** (or **`403`** on workspace switching) to avoid leaking resource existence.

## Join-Code Security Controls (M10.1)

- **128-bit CSPRNG entropy:** Generated via `secrets.token_bytes(16)` encoded as uppercase RFC 4648 Base32 (`UPK-XXXXX-XXXXX-XXXXX-XXXXX-XXXXXX`).
- **Hash-only persistence:** Only the SHA-256 hex digest (`code_hash UNIQUE`) is stored in `organization_join_codes`. Plaintext codes are returned **once** upon creation/replacement, never listed, never stored in `localStorage`, and never logged even on validation failure.
- **Expiration, revocation & limits:** Enforced in both app logic and PostgreSQL CHECK constraints (`max_redemptions` `1..1000`, `0 <= redemption_count <= max_redemptions`, `expires_at > created_at`).
- **Concurrency safety:** Redemption acquires a PostgreSQL **`SELECT ... FOR UPDATE`** row lock so simultaneous redemptions cannot exceed `max_redemptions` (verified by 4-thread race test).
- **Least privilege:** Codes grant **Member** access only to one specific team. Existing Managers/Admins are never silently demoted, and ambiguous Manager cross-team redemptions return `409` requiring explicit Admin assignment.
- **Abuse prevention:** `join_code_attempts` enforces a multi-replica-safe DB rate limit of **10 failed attempts / 15 minutes** per user (`429`) without storing submitted plaintext codes.
- **Revocation & membership removal:** Removing a non-Admin clears `active_organization_id`/`active_team_id` on their sessions pointing to that org so access ends immediately while preserving global user identity, dependencies, and scan history.

## Authentication & Session Controls

- **Google OAuth 2.0 / OIDC via `authlib`:** Minimal scopes (`openid email profile`). No manual OAuth cryptography.
- **Token & claim validation:** Verifies single-use server-side `oauth_states` (SHA-256 hashed in PostgreSQL, multi-replica safe), OIDC `nonce`, JWKS signature, `iss` (`accounts.google.com` / `https://accounts.google.com`), `aud == GOOGLE_CLIENT_ID`, `exp`, non-blank `sub`, and `email_verified == True`.
- **Stable external identity:** Users keyed by `UNIQUE(auth_provider, external_subject)` (Google `sub`), never email alone.
- **Opaque server-side sessions:** Raw random cookie token is never persisted — only its SHA-256 `token_hash` is stored in `sessions`. Cookies use `HttpOnly`, `SameSite=Lax`, and `Secure=True` automatically outside `development`/`test`.
- **CSRF protection:** Every mutating cookie-authenticated endpoint requires `X-CSRF-Token` matched with `hmac.compare_digest`. CSRF tokens live in React memory only (never `localStorage`).
- **Open-redirect prevention:** `sanitize_redirect_path()` permits only single-leading-slash relative paths.
- **No dev bypasses:** The temporary M2–M7 `DEV_WORKSPACE_*` unauthenticated bypass has been **completely removed**.

## External API, Database & Browser Security

- **SSRF defense (GitHub):** Strict URL parsing allows only `https://github.com/<owner>/<repo>` and issues requests exclusively to fixed `https://api.github.com/repos/{owner}/{repo}`.
- **Safe external links:** Frontend `safeExternalUrl()` allows only `http:` / `https:` with `rel="noopener noreferrer"`.
- **Bounded responses & pagination:** Provider HTTP calls enforce explicit timeouts, bounded retries, response size cap (`HTTP_MAX_RESPONSE_BYTES=5 MiB`), and bounded OSV pagination (`MAX_OSV_PAGES=5`, fails closed if exceeded).
- **CORS:** Explicit allowlist only (`BACKEND_CORS_ORIGINS`); wildcard `*` rejected by Pydantic settings validation. `allow_credentials=True` enabled strictly for HttpOnly session cookie auth.
- **Historical & relational integrity:** `ON DELETE RESTRICT` protects organizations, teams, dependencies, scan runs, and provider records. Composite FKs enforce `team_memberships` belong to both the same organization's team and an existing organization membership.
- **Secrets hygiene:** `.env*` ignored by Git and `.dockerignore`; secret fields marked `repr=False`; structured logger redacts sensitive keys.

## Demo Authentication & Sandbox Isolation (M10.2)

- **Separate credential model:** Password hashes live strictly in `demo_credentials` (`user_id`, Argon2id `password_hash`, `is_active`, `expires_at`), never on Google OAuth accounts.
- **Argon2id (`argon2-cffi 25.1.0`):** `time_cost=2`, `memory_cost=65536` (64 MiB), `parallelism=2`, library-managed salt. Dummy Argon2id hash equalizes verification time for unknown emails. DB transaction is released **before** Argon2id hashing runs.
- **Disabled by default:** `DEMO_LOGIN_ENABLED=false`. When disabled (or account inactive/expired), both new logins **and existing demo sessions** immediately fail (`403`/`401`).
- **Pre-auth login CSRF & abuse prevention:** `POST /api/auth/demo/login` validates `Origin` against allowed origins (`403` on cross-origin) and enforces advisory-locked DB-backed limits in `demo_login_attempts` (default `8`/email, `20`/source peer IP per `15m`; `429` on exceed). No arbitrary `X-Forwarded-For` spoofing; no plaintext emails or passwords stored/logged.
- **Strict sandbox isolation (`organizations.is_demo`):**
  - Demo users (`auth_provider='demo'`) see **only** `is_demo=True` organizations; Google users see **only** `is_demo=False`.
  - Demo accounts cannot create unrelated orgs (`403`), join real orgs via codes (`400`), add real users (`403`), or switch into real orgs (`403`).
  - Real users cannot join the demo sandbox via join codes (`400`) or be added by Demo Admin (`403`).
  - Primary assessor accounts cannot be deleted via the UI/API so assessors cannot lock themselves out.
- **Production password policy:** Weak local passwords and passwords `<12` chars are rejected outside `development`/`test` (or when `--production` is passed).
- **Demo scan cap:** Shared demo organization capped at `DEMO_SCAN_MAX_PER_WINDOW=15` scans per `10m` (`429`) to prevent exhausting PyPI/OSV/GitHub quotas.
- **CSRF root-cause note:** A previously reported `"Invalid or missing CSRF token."` error when creating join codes occurs when two accounts share one browser profile's cookie jar across tabs (Tab 2 overwrites the shared `upkeep_session` cookie while Tab 1 still sends the previous session's in-memory `X-CSRF-Token`). Use separate browser profiles or incognito windows for multi-account testing.

## Known Remaining Limitations

1. Live Google OAuth sign-in has **not** yet been tested against Google's live endpoint because `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` are not configured locally (verified via mocked tests).
2. Two harmless `AuthlibDeprecationWarning` notices (migrating toward `httpx2` and `joserfc` before Authlib 2.0) and one `StarletteDeprecationWarning` (`httpx` vs `httpx2`).
3. No automated cleanup cron yet for expired `sessions` / consumed `oauth_states`.
4. No rate limiting on `/api/auth/*` or `/api/dependencies/*/scans` beyond concurrency lock and Cloud Run limits (add Cloud Armor / reverse-proxy rate limits when scaling publicly).
