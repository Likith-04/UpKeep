import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.session import (
    assert_safe_test_database_url,
    create_db_engine,
    get_db,
    verify_connected_test_database,
)
from app.main import create_app
from app.models import DemoCredential, DemoLoginAttempt, Dependency, Organization, Team, User
from app.repositories import create_dependency, create_organization, create_team
from app.services.demo_auth_service import (
    DEMO_ACCOUNTS,
    DEMO_ORG_SLUG,
    DemoAuthenticationError,
    DemoRateLimitedError,
    authenticate_demo_user,
    hash_identifier,
    verify_password,
)
from app.services.demo_provision_service import (
    DemoCollisionError,
    DemoPasswordPolicyError,
    provision_demo_environment,
    rotate_demo_passwords,
    set_demo_accounts_active,
)
from app.services.join_code_service import create_join_code
from tests.auth_helpers import cleanup_test_org_and_users, create_test_user_with_session

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

pytestmark = [pytest.mark.integration, pytest.mark.api]

TEST_PASSWORDS = {
    "admin@upkeep.demo": "TestAdminPass#2026!",
    "manager@upkeep.demo": "TestManagerPass#2026!",
    "member1@upkeep.demo": "TestMember1Pass#2026!",
    "member2@upkeep.demo": "TestMember2Pass#2026!",
    "member3@upkeep.demo": "TestMember3Pass#2026!",
    "member4@upkeep.demo": "TestMember4Pass#2026!",
    "member5@upkeep.demo": "TestMember5Pass#2026!",
}


@pytest.fixture(scope="module")
def demo_engine() -> Generator[Engine, None, None]:
    if not settings.TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is required for demo auth tests.")
    assert_safe_test_database_url(settings.TEST_DATABASE_URL, dev_database_url=settings.DATABASE_URL)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "database" / "migrations"))
    cfg.cmd_opts = type("CmdOpts", (), {"x": ["target=test"]})()
    command.upgrade(cfg, "head")
    engine = create_db_engine(settings.TEST_DATABASE_URL, pool_size=6, max_overflow=4)
    with engine.connect() as conn:
        verify_connected_test_database(conn)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def demo_env(demo_engine: Engine) -> Generator[tuple[sessionmaker[Session], dict[str, uuid.UUID]], None, None]:
    factory = sessionmaker(bind=demo_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    # Clean any prior demo sandbox rows safely inside upkeep_test only.
    with factory() as s:
        s.execute(delete(DemoLoginAttempt))
        old_demo_org = s.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
        old_demo_users = list(s.scalars(select(User.id).where(User.auth_provider == "demo")).all())
        cleanup_test_org_and_users(
            s,
            org_ids=[old_demo_org.id] if old_demo_org else [],
            user_ids=old_demo_users,
        )

    real_org_ids: list[uuid.UUID] = []
    real_user_ids: list[uuid.UUID] = []
    with factory() as s:
        real_org = create_organization(s, name="Real Corp", slug=f"real-{uuid.uuid4().hex[:8]}")
        real_team = create_team(s, organization_id=real_org.id, name="Real Team", slug="real-team")
        real_dep = create_dependency(
            s, organization_id=real_org.id, team_id=real_team.id,
            package_name="django", normalized_package_name="django",
            installed_version="5.0.0", canonical_version="5",
        )
        real_u, _, _ = create_test_user_with_session(s, org=real_org, team=real_team, role="admin")
        real_org_ids.append(real_org.id)
        real_user_ids.append(real_u.id)
        ids = {
            "real_org_id": real_org.id,
            "real_team_id": real_team.id,
            "real_dep_id": real_dep.id,
            "real_user_id": real_u.id,
        }

    try:
        yield factory, ids
    finally:
        with factory() as s:
            s.execute(delete(DemoLoginAttempt))
            demo_org = s.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
            demo_users = list(s.scalars(select(User.id).where(User.auth_provider == "demo")).all())
            cleanup_test_org_and_users(
                s,
                org_ids=real_org_ids + ([demo_org.id] if demo_org else []),
                user_ids=real_user_ids + demo_users,
            )


def _client(factory: sessionmaker[Session]) -> TestClient:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def test_provision_idempotent_hash_policy_and_all_seven_accounts(
    demo_env: tuple[sessionmaker[Session], dict[str, uuid.UUID]],
) -> None:
    factory, ids = demo_env
    with factory() as s:
        # Production policy rejects weak passwords
        with pytest.raises(DemoPasswordPolicyError):
            provision_demo_environment(
                s,
                passwords={"admin@upkeep.demo": "admin"},
                strict_password_policy=True,
            )

        res1 = provision_demo_environment(s, passwords=TEST_PASSWORDS, expires_days=30)
        assert res1["users_created"] == 7
        assert res1["dependencies_created"] == 6

        # Second run is fully idempotent and preserves passwords & real data
        res2 = provision_demo_environment(s, passwords=TEST_PASSWORDS, expires_days=30)
        assert res2["users_created"] == 0
        assert res2["users_existing"] == 7
        assert res2["dependencies_created"] == 0
        assert res2["dependencies_existing"] == 6

        # Passwords stored as Argon2id hashes (never plaintext)
        admin_u = s.scalar(select(User).where(User.email == "admin@upkeep.demo"))
        assert admin_u is not None and admin_u.auth_provider == "demo"
        cred = s.get(DemoCredential, admin_u.id)
        assert cred is not None and cred.password_hash.startswith("$argon2id$")
        assert verify_password(cred.password_hash, TEST_PASSWORDS["admin@upkeep.demo"])
        assert not verify_password(cred.password_hash, "wrong")
        assert not verify_password("malformed-hash", "wrong")

        # Real user org untouched
        assert s.get(Organization, ids["real_org_id"]) is not None

    client = _client(factory)
    with patch.object(settings, "DEMO_LOGIN_ENABLED", False):
        assert client.get("/api/auth/config").json()["demo_login_enabled"] is False
        assert (
            client.post(
                "/api/auth/demo/login",
                json={"email": "admin@upkeep.demo", "password": TEST_PASSWORDS["admin@upkeep.demo"]},
            ).status_code
            == 403
        )

    with patch.object(settings, "DEMO_LOGIN_ENABLED", True):
        assert client.get("/api/auth/config").json()["demo_login_enabled"] is True

        # Cross-origin login CSRF rejected
        assert (
            client.post(
                "/api/auth/demo/login",
                json={"email": "admin@upkeep.demo", "password": TEST_PASSWORDS["admin@upkeep.demo"]},
                headers={"Origin": "https://evil.example.com"},
            ).status_code
            == 403
        )

        # All 7 demo accounts authenticate cleanly (case-insensitive email)
        for acc in DEMO_ACCOUNTS:
            c = _client(factory)
            r = c.post(
                "/api/auth/demo/login",
                json={"email": acc["email"].upper(), "password": TEST_PASSWORDS[acc["email"]]},
            )
            assert r.status_code == 200, f"Login failed for {acc['email']}"
            body = r.json()
            assert "password_hash" not in r.text
            assert body["user"]["auth_provider"] == "demo"
            assert body["active_workspace"]["is_demo"] is True
            assert body["active_workspace"]["role"] == acc["role"]
            assert c.post("/api/auth/logout", headers={"X-CSRF-Token": body["csrf_token"]}).status_code == 204
            assert c.get("/api/auth/me").status_code == 401


def test_demo_rbac_sandbox_isolation_and_csrf_enforcement(
    demo_env: tuple[sessionmaker[Session], dict[str, uuid.UUID]],
) -> None:
    factory, ids = demo_env
    with factory() as s:
        provision_demo_environment(s, passwords=TEST_PASSWORDS, expires_days=30)
        demo_org = s.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
        assert demo_org is not None
        teams = {t.slug: t for t in s.scalars(select(Team).where(Team.organization_id == demo_org.id)).all()}
        real_org = s.get(Organization, ids["real_org_id"])
        real_user = s.get(User, ids["real_user_id"])
        assert real_org is not None and real_user is not None
        real_join = create_join_code(
            s, organization_id=real_org.id, team_id=ids["real_team_id"], created_by_user_id=real_user.id
        )
        demo_join = create_join_code(
            s, organization_id=demo_org.id, team_id=teams["backend-engineering"].id,
            created_by_user_id=s.scalar(select(User.id).where(User.email == "admin@upkeep.demo")),
        )
        ai_dep = s.scalar(
            select(Dependency).where(
                Dependency.organization_id == demo_org.id,
                Dependency.team_id == teams["ai-engineering"].id,
            )
        )
        be_dep = s.scalar(
            select(Dependency).where(
                Dependency.organization_id == demo_org.id,
                Dependency.team_id == teams["backend-engineering"].id,
            )
        )
        assert ai_dep is not None and be_dep is not None
        demo_org_id, ai_team_id, be_team_id = demo_org.id, teams["ai-engineering"].id, teams["backend-engineering"].id
        real_user_email = real_user.email
        real_join_code, demo_join_code = real_join.code, demo_join.code

    with patch.object(settings, "DEMO_LOGIN_ENABLED", True):
        admin_c = _client(factory)
        admin_me = admin_c.post(
            "/api/auth/demo/login",
            json={"email": "admin@upkeep.demo", "password": TEST_PASSWORDS["admin@upkeep.demo"]},
        ).json()
        admin_csrf = {"X-CSRF-Token": admin_me["csrf_token"]}

        mgr_c = _client(factory)
        mgr_me = mgr_c.post(
            "/api/auth/demo/login",
            json={"email": "manager@upkeep.demo", "password": TEST_PASSWORDS["manager@upkeep.demo"]},
        ).json()
        mgr_csrf = {"X-CSRF-Token": mgr_me["csrf_token"]}

        mem1_c = _client(factory)
        mem1_me = mem1_c.post(
            "/api/auth/demo/login",
            json={"email": "member1@upkeep.demo", "password": TEST_PASSWORDS["member1@upkeep.demo"]},
        ).json()
        mem1_csrf = {"X-CSRF-Token": mem1_me["csrf_token"]}

        # Missing/wrong/other-session CSRF rejected
        assert admin_c.post(f"/api/orgs/{demo_org_id}/join-codes", json={"team_id": str(be_team_id)}).status_code == 403
        assert admin_c.post(
            f"/api/orgs/{demo_org_id}/join-codes",
            json={"team_id": str(be_team_id)},
            headers=mgr_csrf,
        ).status_code == 403
        assert admin_c.post(
            f"/api/orgs/{demo_org_id}/join-codes",
            json={"team_id": str(be_team_id)},
            headers=admin_csrf,
        ).status_code == 201

        # Demo Admin sees both teams, CANNOT access real org, create unrelated org, join real org, or add real user
        assert len(admin_c.get(f"/api/orgs/{demo_org_id}/teams").json()) == 2
        assert admin_c.get(f"/api/dependencies/{ids['real_dep_id']}").status_code == 404
        assert admin_c.post("/api/orgs", json={"organization_name": "Escape", "team_name": "Core"}, headers=admin_csrf).status_code == 403
        assert admin_c.post("/api/orgs/join", json={"code": real_join_code}, headers=admin_csrf).status_code == 400
        assert admin_c.post(
            f"/api/orgs/{demo_org_id}/members",
            json={"email": real_user_email, "role": "member", "team_ids": [str(be_team_id)]},
            headers=admin_csrf,
        ).status_code == 403

        # Primary demo account cannot be removed
        assert admin_c.delete(f"/api/orgs/{demo_org_id}/members/{mgr_me['user']['id']}", headers=admin_csrf).status_code == 409

        # Demo Manager can access Backend Engineering, CANNOT access AI Engineering or admin endpoints
        assert mgr_c.get(f"/api/dependencies/{be_dep.id}").status_code == 200
        assert mgr_c.get(f"/api/dependencies/{ai_dep.id}").status_code == 404
        assert mgr_c.post(
            "/api/orgs/active",
            json={"organization_id": str(demo_org_id), "team_id": str(ai_team_id)},
            headers=mgr_csrf,
        ).status_code == 403
        assert mgr_c.get(f"/api/orgs/{demo_org_id}/members").status_code == 403

        # Demo Member 1 read-only in Backend Engineering
        assert mem1_c.get(f"/api/dependencies/{be_dep.id}").status_code == 200
        assert mem1_c.get(f"/api/dependencies/{ai_dep.id}").status_code == 404
        assert mem1_c.post("/api/dependencies", json={"package_name": "click", "installed_version": "8.1.7"}, headers=mem1_csrf).status_code == 403
        assert mem1_c.post(f"/api/dependencies/{be_dep.id}/scans", headers=mem1_csrf).status_code == 403

        # Real Google user CANNOT join demo org via join code
        with factory() as s:
            _ru, ru_cookies, ru_csrf = create_test_user_with_session(s, org=None, team=None)
        real_c = _client(factory)
        real_c.cookies.update(ru_cookies)
        assert real_c.post("/api/orgs/join", json={"code": demo_join_code}, headers=ru_csrf).status_code == 400

        # Google user CANNOT authenticate via demo login
        assert real_c.post("/api/auth/demo/login", json={"email": real_user_email, "password": "anything"}).status_code == 401

        # Disabling demo login immediately invalidates existing demo sessions!
        with patch.object(settings, "DEMO_LOGIN_ENABLED", False):
            assert admin_c.get("/api/auth/me").status_code == 401
            assert mgr_c.get("/api/dependencies").status_code == 401


def test_demo_expiry_disable_rotation_and_concurrent_rate_limit(
    demo_env: tuple[sessionmaker[Session], dict[str, uuid.UUID]],
) -> None:
    factory, _ids = demo_env
    with factory() as s:
        provision_demo_environment(s, passwords=TEST_PASSWORDS, expires_days=30)

        # Rotate password explicitly
        rotate_demo_passwords(s, passwords={"member5@upkeep.demo": "RotatedNewPass#2026!"})
        with pytest.raises(DemoAuthenticationError):
            with patch.object(settings, "DEMO_LOGIN_ENABLED", True):
                authenticate_demo_user(s, email="member5@upkeep.demo", password=TEST_PASSWORDS["member5@upkeep.demo"], source_ip="127.0.0.1")

        # Disable accounts blocks auth
        set_demo_accounts_active(s, active=False)
        with pytest.raises(DemoAuthenticationError):
            with patch.object(settings, "DEMO_LOGIN_ENABLED", True):
                authenticate_demo_user(s, email="member5@upkeep.demo", password="RotatedNewPass#2026!", source_ip="127.0.0.1")
        set_demo_accounts_active(s, active=True)

        # Expired account blocked
        m4 = s.scalar(select(User).where(User.email == "member4@upkeep.demo"))
        assert m4 is not None
        cred4 = s.get(DemoCredential, m4.id)
        assert cred4 is not None
        cred4.expires_at = datetime.now(UTC) - timedelta(hours=1)
        s.commit()
        with pytest.raises(DemoAuthenticationError):
            with patch.object(settings, "DEMO_LOGIN_ENABLED", True):
                authenticate_demo_user(s, email="member4@upkeep.demo", password=TEST_PASSWORDS["member4@upkeep.demo"], source_ip="127.0.0.1")

    # Concurrent failed attempts strictly capped by advisory-locked DB rate limit
    def bad_attempt(_i: int) -> str:
        with factory() as ws:
            try:
                with (
                    patch.object(settings, "DEMO_LOGIN_ENABLED", True),
                    patch.object(settings, "DEMO_LOGIN_MAX_ATTEMPTS_PER_EMAIL", 5),
                ):
                    authenticate_demo_user(ws, email="admin@upkeep.demo", password="wrong", source_ip="10.0.0.1")
                return "ok"
            except DemoAuthenticationError:
                return "401"
            except DemoRateLimitedError:
                return "429"

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(bad_attempt, range(8)))
    assert outcomes.count("401") <= 5
    assert outcomes.count("429") >= 3

    # Collision with existing Google email fails safely
    with factory() as s:
        s.execute(delete(DemoLoginAttempt))
        gu = User(
            auth_provider="google",
            external_subject="g-sub-collision",
            email="member5@upkeep.demo",
            email_verified=True,
            display_name="Real Google",
        )
        s.add(gu)
        s.commit()
        with pytest.raises(DemoCollisionError):
            provision_demo_environment(s, passwords=TEST_PASSWORDS)
        s.delete(gu)
        s.commit()
    assert hash_identifier("a") != hash_identifier("b")
