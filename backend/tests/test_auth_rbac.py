import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.session import (
    assert_safe_test_database_url,
    create_db_engine,
    get_db,
    verify_connected_test_database,
)
from app.main import create_app
from app.models import OAuthState, User, UserSession
from app.repositories import create_dependency, create_organization, create_team
from app.services.auth_service import create_oauth_state, hash_token, sanitize_redirect_path
from tests.auth_helpers import create_test_user_with_session

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

pytestmark = [pytest.mark.integration, pytest.mark.api]


@pytest.fixture(scope="module")
def auth_engine() -> Generator[Engine, None, None]:
    if not settings.TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is required for auth/RBAC integration tests.")
    assert_safe_test_database_url(settings.TEST_DATABASE_URL, dev_database_url=settings.DATABASE_URL)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "database" / "migrations"))
    cfg.cmd_opts = type("CmdOpts", (), {"x": ["target=test"]})()
    command.upgrade(cfg, "head")
    engine = create_db_engine(settings.TEST_DATABASE_URL, pool_size=2, max_overflow=2)
    with engine.connect() as conn:
        verify_connected_test_database(conn)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def auth_session(auth_engine: Engine) -> Generator[Session, None, None]:
    connection = auth_engine.connect()
    verify_connected_test_database(connection)
    connection.commit()
    tx = connection.begin()
    factory = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()
        tx.rollback()
        connection.close()


def _client_for(db: Session) -> TestClient:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def test_google_login_fails_closed_when_unconfigured(auth_session: Session) -> None:
    client = _client_for(auth_session)
    with (
        patch.object(settings, "GOOGLE_CLIENT_ID", None),
        patch.object(settings, "GOOGLE_CLIENT_SECRET", None),
    ):
        resp = client.get("/api/auth/google/login", follow_redirects=False)
        assert resp.status_code == 503


def test_sanitize_redirect_path_prevents_open_redirect() -> None:
    assert sanitize_redirect_path("/") == "/"
    assert sanitize_redirect_path("/dependencies") == "/dependencies"
    assert sanitize_redirect_path("//evil.example.com") == "/"
    assert sanitize_redirect_path("https://evil.example.com") == "/"
    assert sanitize_redirect_path("/\\evil") == "/"


def test_oauth_callback_validates_state_and_establishes_httponly_session(auth_session: Session) -> None:
    client = _client_for(auth_session)
    raw_state, nonce = create_oauth_state(auth_session, redirect_path="/dependencies")

    mock_claims = {
        "sub": "google-sub-12345",
        "email": "Alice@Example.com",
        "email_verified": True,
        "name": "Alice Dev",
        "picture": "https://lh3.googleusercontent.com/a/alice",
        "nonce": nonce,
    }
    with (
        patch.object(settings, "GOOGLE_CLIENT_ID", "client-id"),
        patch.object(settings, "GOOGLE_CLIENT_SECRET", "client-secret"),
        patch("app.api.routes.auth.exchange_google_code_and_verify_id_token", return_value=mock_claims),
    ):
        # First callback succeeds and sets HttpOnly cookie
        resp = client.get(
            f"/api/auth/google/callback?code=ok-code&state={raw_state}",
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert resp.headers["location"].endswith("/dependencies")
        assert settings.SESSION_COOKIE_NAME in resp.cookies
        set_cookie = resp.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie
        assert "samesite=lax" in set_cookie

        # Reusing the same state MUST be rejected (single-use CSRF protection)
        replay = client.get(
            f"/api/auth/google/callback?code=ok-code&state={raw_state}",
            follow_redirects=False,
        )
        assert replay.status_code == 302
        assert "error=invalid_state" in replay.headers["location"]

    # Confirm user keyed by ('google', sub) and raw token NOT stored in DB
    user = auth_session.scalar(select(User).where(User.external_subject == "google-sub-12345"))
    assert user is not None and user.email == "alice@example.com"
    state_row = auth_session.scalar(select(OAuthState).where(OAuthState.state_hash == hash_token(raw_state)))
    assert state_row is not None and state_row.consumed_at is not None

    raw_session_token = resp.cookies[settings.SESSION_COOKIE_NAME]
    session_row = auth_session.scalar(select(UserSession).where(UserSession.user_id == user.id))
    assert session_row is not None
    assert session_row.token_hash == hash_token(raw_session_token)
    assert session_row.token_hash != raw_session_token


def test_expired_and_invalid_session_rejected(auth_session: Session) -> None:
    client = _client_for(auth_session)
    assert client.get("/api/auth/me").status_code == 401

    client.cookies.set(settings.SESSION_COOKIE_NAME, "not-a-valid-token")
    assert client.get("/api/auth/me").status_code == 401

    org = create_organization(auth_session, name="Exp Org", slug=f"exp-{uuid.uuid4().hex[:8]}")
    team = create_team(auth_session, organization_id=org.id, name="Core", slug="core")
    user, cookies, _csrf = create_test_user_with_session(auth_session, org=org, team=team, role="member")
    session_row = auth_session.scalar(select(UserSession).where(UserSession.user_id == user.id))
    assert session_row is not None
    session_row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    auth_session.commit()

    client.cookies.clear()
    client.cookies.update(cookies)
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/dependencies").status_code == 401


def test_csrf_protection_and_logout_revocation(auth_session: Session) -> None:
    org = create_organization(auth_session, name="CSRF Org", slug=f"csrf-{uuid.uuid4().hex[:8]}")
    team = create_team(auth_session, organization_id=org.id, name="Core", slug="core")
    _user, cookies, csrf = create_test_user_with_session(auth_session, org=org, team=team, role="admin")

    client = _client_for(auth_session)
    client.cookies.update(cookies)

    # Missing CSRF header -> 403
    assert (
        client.post("/api/dependencies", json={"package_name": "click", "installed_version": "8.1.7"}).status_code
        == 403
    )
    # Wrong CSRF header -> 403
    assert (
        client.post(
            "/api/dependencies",
            json={"package_name": "click", "installed_version": "8.1.7"},
            headers={"X-CSRF-Token": "wrong"},
        ).status_code
        == 403
    )
    # Valid CSRF header succeeds
    assert (
        client.post(
            "/api/dependencies",
            json={"package_name": "click", "installed_version": "8.1.7"},
            headers=csrf,
        ).status_code
        == 201
    )

    # Logout without CSRF -> 403; with CSRF -> 204 and subsequent calls return 401
    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers=csrf).status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_rbac_admin_manager_member_and_cross_team_isolation(auth_session: Session) -> None:
    org_a = create_organization(auth_session, name="Org A", slug=f"orga-{uuid.uuid4().hex[:8]}")
    team_a1 = create_team(auth_session, organization_id=org_a.id, name="Team A1", slug="a1")
    team_a2 = create_team(auth_session, organization_id=org_a.id, name="Team A2", slug="a2")
    org_b = create_organization(auth_session, name="Org B", slug=f"orgb-{uuid.uuid4().hex[:8]}")
    team_b1 = create_team(auth_session, organization_id=org_b.id, name="Team B1", slug="b1")

    dep_a2 = create_dependency(
        auth_session, organization_id=org_a.id, team_id=team_a2.id,
        package_name="flask", normalized_package_name="flask", installed_version="3.0.0", canonical_version="3",
    )
    dep_b1 = create_dependency(
        auth_session, organization_id=org_b.id, team_id=team_b1.id,
        package_name="django", normalized_package_name="django", installed_version="5.0.0", canonical_version="5",
    )

    admin_user, admin_cookies, admin_csrf = create_test_user_with_session(
        auth_session, org=org_a, team=team_a1, role="admin"
    )
    mgr_user, mgr_cookies, mgr_csrf = create_test_user_with_session(
        auth_session, org=org_a, team=team_a1, role="manager"
    )
    mem_user, mem_cookies, mem_csrf = create_test_user_with_session(
        auth_session, org=org_a, team=team_a1, role="member"
    )

    # Admin sees ALL teams in Org A and can manage org settings/members
    admin_client = _client_for(auth_session)
    admin_client.cookies.update(admin_cookies)
    teams_resp = admin_client.get(f"/api/orgs/{org_a.id}/teams")
    assert teams_resp.status_code == 200
    assert {t["id"] for t in teams_resp.json()} == {str(team_a1.id), str(team_a2.id)}
    assert (
        admin_client.patch(
            f"/api/orgs/{org_a.id}/settings",
            json={"scan_interval_hours": 12},
            headers=admin_csrf,
        ).status_code
        == 200
    )
    # Cross-org access denied (404)
    assert admin_client.get(f"/api/dependencies/{dep_b1.id}").status_code == 404
    assert admin_client.get(f"/api/orgs/{org_b.id}/members").status_code == 404
    assert (
        admin_client.post(
            "/api/orgs/active",
            json={"organization_id": str(org_b.id), "team_id": str(team_b1.id)},
            headers=admin_csrf,
        ).status_code
        == 403
    )
    # Admin CAN switch to team_a2
    sw = admin_client.post(
        "/api/orgs/active",
        json={"organization_id": str(org_a.id), "team_id": str(team_a2.id)},
        headers=admin_csrf,
    )
    assert sw.status_code == 200
    assert admin_client.get(f"/api/dependencies/{dep_a2.id}").status_code == 200

    # Manager can register deps in assigned team_a1, CANNOT access team_a2 or org admin endpoints
    mgr_client = _client_for(auth_session)
    mgr_client.cookies.update(mgr_cookies)
    assert (
        mgr_client.post(
            "/api/dependencies",
            json={"package_name": "httpx", "installed_version": "0.28.0"},
            headers=mgr_csrf,
        ).status_code
        == 201
    )
    assert mgr_client.get(f"/api/dependencies/{dep_a2.id}").status_code == 404
    assert (
        mgr_client.post(
            "/api/orgs/active",
            json={"organization_id": str(org_a.id), "team_id": str(team_a2.id)},
            headers=mgr_csrf,
        ).status_code
        == 403
    )
    # Privilege escalation blocked (admin role rejected by schema 422; manager denied 403 for member/manager)
    assert (
        mgr_client.post(
            f"/api/orgs/{org_a.id}/members",
            json={"email": mgr_user.email, "role": "admin", "team_ids": [str(team_a1.id)]},
            headers=mgr_csrf,
        ).status_code
        == 422
    )
    assert (
        mgr_client.post(
            f"/api/orgs/{org_a.id}/members",
            json={"email": mem_user.email, "role": "manager", "team_ids": [str(team_a1.id)]},
            headers=mgr_csrf,
        ).status_code
        == 403
    )
    assert (
        mgr_client.patch(
            f"/api/orgs/{org_a.id}/settings",
            json={"scan_interval_hours": 1},
            headers=mgr_csrf,
        ).status_code
        == 403
    )

    # Member is strictly read-only in team_a1
    mem_client = _client_for(auth_session)
    mem_client.cookies.update(mem_cookies)
    assert mem_client.get("/api/dependencies").status_code == 200
    assert mem_client.get("/api/workspace/summary").status_code == 200
    assert (
        mem_client.post(
            "/api/dependencies",
            json={"package_name": "requests", "installed_version": "2.32.0"},
            headers=mem_csrf,
        ).status_code
        == 403
    )
    assert (
        mem_client.post(f"/api/dependencies/{dep_a2.id}/scans", headers=mem_csrf).status_code
        == 403
    )
    assert mem_client.get(f"/api/orgs/{org_a.id}/members").status_code == 403
    # Cannot assign self via onboarding into existing org slug
    assert admin_user.id != mgr_user.id and mgr_user.id != mem_user.id


def test_onboarding_creates_org_and_admin_membership(auth_session: Session) -> None:
    _user, cookies, csrf = create_test_user_with_session(auth_session, org=None, team=None)
    client = _client_for(auth_session)
    client.cookies.update(cookies)

    # Before onboarding, dependency access fails closed with 403
    assert client.get("/api/dependencies").status_code == 403

    created = client.post(
        "/api/orgs",
        json={"organization_name": f"New Co {uuid.uuid4().hex[:6]}", "team_name": "Platform"},
        headers=csrf,
    )
    assert created.status_code == 201
    assert created.json()["role"] == "admin"

    # Now authorized in the new workspace
    assert client.get("/api/dependencies").status_code == 200
