# UPkeep Security Architecture & Permission Matrix

## RBAC Permission Matrix

All permissions are enforced on the **FastAPI backend** (`backend/app/api/deps.py` and `backend/app/api/routes/*.py`). Frontend visibility changes are UX only.

| Action / Endpoint | Unauthenticated | Member | Manager | Admin |
| --- | :---: | :---: | :---: | :---: |
| `GET /api/health`, `/api/health/ready` | ✅ | ✅ | ✅ | ✅ |
| `GET /api/auth/me` | `401` | ✅ | ✅ | ✅ |
| `POST /api/auth/logout` *(CSRF)* | `401` | ✅ | ✅ | ✅ |
| `POST /api/orgs` (create new org + team, becomes Admin) *(CSRF)* | `401` | ✅ | ✅ | ✅ |
| `POST /api/orgs/active` (switch to authorized org/team) *(CSRF)* | `401` | Assigned only | Assigned only | Any org team |
| `GET /api/workspace/{summary,security,activity}` | `401` | Active team | Active team | Active team |
| `GET /api/dependencies`, `/{id}`, `/{id}/scans*` | `401` | Active team | Active team | Active team |
| `POST /api/dependencies` *(CSRF)* | `401` | `403` | Assigned team | Any org team |
| `POST /api/dependencies/{id}/scans` *(CSRF)* | `401` | `403` | Assigned team | Any org team |
| `GET /api/orgs/{org_id}/teams` | `401` | Assigned only | Assigned only | All org teams |
| `POST /api/orgs/{org_id}/teams` *(CSRF)* | `401` | `403` | `403` | ✅ |
| `GET / POST /api/orgs/{org_id}/members` *(CSRF on POST)* | `401` | `403` | `403` | ✅ |
| `PATCH /api/orgs/{org_id}/settings` *(CSRF)* | `401` | `403` | `403` | ✅ |
| `POST /api/internal/scans/run` | `X-Scheduler-Secret` (`503` unset / `403` invalid) | — | — | — |

Cross-organization or unassigned-team resource lookups return **`404`** (or **`403`** on workspace switching) to avoid leaking resource existence.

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

## Known Remaining Limitations

1. Live Google OAuth sign-in has **not** yet been tested against Google's live endpoint because `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` are not configured locally (verified via mocked tests).
2. Two harmless `AuthlibDeprecationWarning` notices (migrating toward `httpx2` and `joserfc` before Authlib 2.0) and one `StarletteDeprecationWarning` (`httpx` vs `httpx2`).
3. No automated cleanup cron yet for expired `sessions` / consumed `oauth_states`.
4. No rate limiting on `/api/auth/*` or `/api/dependencies/*/scans` beyond concurrency lock and Cloud Run limits (add Cloud Armor / reverse-proxy rate limits when scaling publicly).
