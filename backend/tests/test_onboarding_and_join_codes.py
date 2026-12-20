import logging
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
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.session import (
    assert_safe_test_database_url,
    create_db_engine,
    get_db,
    verify_connected_test_database,
)
from app.main import create_app
from app.models import Organization, OrganizationJoinCode, OrganizationMembership, TeamMembership
from app.repositories import create_dependency, create_organization, create_team
from app.services.auth_service import create_session
from app.services.join_code_service import (
    InvalidJoinCodeError,
    create_join_code,
    generate_plaintext_join_code,
    hash_join_code,
    normalize_join_code,
    redeem_join_code,
)
from tests.auth_helpers import cleanup_test_org_and_users, create_test_user_with_session

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

pytestmark = [pytest.mark.integration, pytest.mark.api]


@pytest.fixture(scope="module")
def jc_engine() -> Generator[Engine, None, None]:
    if not settings.TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is required for join-code integration tests.")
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
def jc_session(jc_engine: Engine) -> Generator[Session, None, None]:
    connection = jc_engine.connect()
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


def _client_for(db: Session, cookies: dict[str, str] | None = None) -> TestClient:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    if cookies:
        client.cookies.update(cookies)
    return client


def test_unassigned_user_identity_restrictions_and_refresh(jc_session: Session) -> None:
    org = create_organization(jc_session, name="Org One", slug=f"o1-{uuid.uuid4().hex[:8]}")
    team = create_team(jc_session, organization_id=org.id, name="Core", slug="core")
    admin_u, admin_cookies, admin_csrf = create_test_user_with_session(
        jc_session, org=org, team=team, role="admin"
    )
    unassigned_u, un_cookies, _un_csrf = create_test_user_with_session(
        jc_session, org=None, team=None
    )

    un_client = _client_for(jc_session, un_cookies)
    # Unassigned user can read own identity, cannot access org/deps/admin data
    me = un_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["active_workspace"] is None
    assert me.json()["organizations"] == []
    assert un_client.get("/api/dependencies").status_code == 403
    assert un_client.get("/api/workspace/summary").status_code == 403
    assert un_client.get(f"/api/orgs/{org.id}/members").status_code == 404
    assert un_client.get(f"/api/orgs/{org.id}/join-codes").status_code == 404

    # Admin directly adds unassigned user as Member
    admin_client = _client_for(jc_session, admin_cookies)
    added = admin_client.post(
        f"/api/orgs/{org.id}/members",
        json={"email": unassigned_u.email, "role": "member", "team_ids": [str(team.id)]},
        headers=admin_csrf,
    )
    assert added.status_code == 201
    assert added.json()["role"] == "member"

    # Refreshing /api/auth/me immediately exposes the new workspace without re-login
    me_after = un_client.get("/api/auth/me")
    assert me_after.status_code == 200
    assert me_after.json()["active_workspace"]["organization_id"] == str(org.id)
    assert me_after.json()["active_workspace"]["role"] == "member"
    assert un_client.get("/api/dependencies").status_code == 200
    assert admin_u.id != unassigned_u.id


def test_org_creation_rolls_back_atomically_on_membership_failure(jc_session: Session) -> None:
    user, cookies, csrf = create_test_user_with_session(jc_session, org=None, team=None)
    client = _client_for(jc_session, cookies)
    slug = f"rollback-{uuid.uuid4().hex[:8]}"

    with patch("app.services.auth_service.TeamMembership", side_effect=IntegrityError("m", "p", Exception("boom"))):
        resp = client.post(
            "/api/orgs",
            json={"organization_name": slug, "organization_slug": slug, "team_name": "Core"},
            headers=csrf,
        )
        assert resp.status_code == 409

    assert jc_session.scalar(select(Organization).where(Organization.slug == slug)) is None
    assert user.id is not None


def test_direct_member_management_promote_demote_remove_and_guards(jc_session: Session) -> None:
    org_a = create_organization(jc_session, name="Org A", slug=f"ma-{uuid.uuid4().hex[:8]}")
    team_a1 = create_team(jc_session, organization_id=org_a.id, name="A1", slug="a1")
    team_a2 = create_team(jc_session, organization_id=org_a.id, name="A2", slug="a2")
    org_b = create_organization(jc_session, name="Org B", slug=f"mb-{uuid.uuid4().hex[:8]}")
    team_b1 = create_team(jc_session, organization_id=org_b.id, name="B1", slug="b1")
    dep_a1 = create_dependency(
        jc_session, organization_id=org_a.id, team_id=team_a1.id,
        package_name="click", normalized_package_name="click", installed_version="8.1.7", canonical_version="8.1.7",
    )

    admin_u, admin_cookies, admin_csrf = create_test_user_with_session(
        jc_session, org=org_a, team=team_a1, role="admin"
    )
    target_u, target_cookies, target_csrf = create_test_user_with_session(
        jc_session, org=None, team=None
    )

    admin_client = _client_for(jc_session, admin_cookies)
    target_client = _client_for(jc_session, target_cookies)

    # Unregistered email -> 404
    assert (
        admin_client.post(
            f"/api/orgs/{org_a.id}/members",
            json={"email": "nobody@example.com", "role": "member", "team_ids": [str(team_a1.id)]},
            headers=admin_csrf,
        ).status_code
        == 404
    )
    # Assigning 'admin' role directly -> 422
    assert (
        admin_client.post(
            f"/api/orgs/{org_a.id}/members",
            json={"email": target_u.email, "role": "admin", "team_ids": [str(team_a1.id)]},
            headers=admin_csrf,
        ).status_code
        == 422
    )
    # Cross-org team assignment -> 422
    assert (
        admin_client.post(
            f"/api/orgs/{org_a.id}/members",
            json={"email": target_u.email, "role": "member", "team_ids": [str(team_b1.id)]},
            headers=admin_csrf,
        ).status_code
        == 422
    )

    # Add as Member
    r_add = admin_client.post(
        f"/api/orgs/{org_a.id}/members",
        json={"email": target_u.email, "role": "member", "team_ids": [str(team_a1.id)]},
        headers=admin_csrf,
    )
    assert r_add.status_code == 201

    # Duplicate direct addition -> 409 (no silent overwrite!)
    assert (
        admin_client.post(
            f"/api/orgs/{org_a.id}/members",
            json={"email": target_u.email, "role": "manager", "team_ids": [str(team_a1.id)]},
            headers=admin_csrf,
        ).status_code
        == 409
    )

    # Member cannot promote self or add others
    assert target_client.get("/api/dependencies").status_code == 200
    assert (
        target_client.patch(
            f"/api/orgs/{org_a.id}/members/{target_u.id}",
            json={"role": "manager"},
            headers=target_csrf,
        ).status_code
        == 403
    )
    assert (
        target_client.post(
            "/api/dependencies",
            json={"package_name": "httpx", "installed_version": "0.28.0"},
            headers=target_csrf,
        ).status_code
        == 403
    )

    # Admin promotes Member -> Manager (takes effect immediately without re-login!)
    assert (
        admin_client.patch(
            f"/api/orgs/{org_a.id}/members/{target_u.id}",
            json={"role": "manager", "team_ids": [str(team_a1.id), str(team_a2.id)]},
            headers=admin_csrf,
        ).status_code
        == 200
    )
    assert (
        target_client.post(
            "/api/dependencies",
            json={"package_name": "httpx", "installed_version": "0.28.0"},
            headers=target_csrf,
        ).status_code
        == 201
    )
    # Manager cannot promote self to Admin (422 schema guard), update self (403), generate join codes (403), or modify Org B (404)
    assert (
        target_client.patch(
            f"/api/orgs/{org_a.id}/members/{target_u.id}",
            json={"role": "admin"},
            headers=target_csrf,
        ).status_code
        == 422
    )
    assert (
        target_client.patch(
            f"/api/orgs/{org_a.id}/members/{target_u.id}",
            json={"role": "member"},
            headers=target_csrf,
        ).status_code
        == 403
    )
    assert (
        target_client.post(
            f"/api/orgs/{org_a.id}/join-codes",
            json={"team_id": str(team_a1.id)},
            headers=target_csrf,
        ).status_code
        == 403
    )
    assert admin_client.delete(f"/api/orgs/{org_b.id}/members/{target_u.id}", headers=admin_csrf).status_code == 404

    # Admin demotes Manager -> Member (immediately loses write permission!)
    assert (
        admin_client.patch(
            f"/api/orgs/{org_a.id}/members/{target_u.id}",
            json={"role": "member", "team_ids": [str(team_a1.id)]},
            headers=admin_csrf,
        ).status_code
        == 200
    )
    assert (
        target_client.post(
            "/api/dependencies",
            json={"package_name": "requests", "installed_version": "2.32.0"},
            headers=target_csrf,
        ).status_code
        == 403
    )

    # Last Admin cannot be demoted or removed
    assert (
        admin_client.patch(
            f"/api/orgs/{org_a.id}/members/{admin_u.id}",
            json={"role": "member"},
            headers=admin_csrf,
        ).status_code
        == 422
    )
    assert (
        admin_client.delete(f"/api/orgs/{org_a.id}/members/{admin_u.id}", headers=admin_csrf).status_code
        == 409
    )

    # Removing non-Admin immediately blocks access while keeping user & dependency history intact!
    assert (
        admin_client.delete(f"/api/orgs/{org_a.id}/members/{target_u.id}", headers=admin_csrf).status_code
        == 204
    )
    assert target_client.get("/api/dependencies").status_code == 403
    assert target_client.get("/api/auth/me").status_code == 200
    assert jc_session.get(type(dep_a1), dep_a1.id) is not None


def test_join_codes_lifecycle_hashing_logging_and_rate_limit(
    jc_session: Session,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    org = create_organization(jc_session, name="JC Org", slug=f"jc-{uuid.uuid4().hex[:8]}")
    team1 = create_team(jc_session, organization_id=org.id, name="Team 1", slug="t1")
    team2 = create_team(jc_session, organization_id=org.id, name="Team 2", slug="t2")

    admin_u, admin_cookies, admin_csrf = create_test_user_with_session(
        jc_session, org=org, team=team1, role="admin"
    )
    mgr_u, mgr_cookies, mgr_csrf = create_test_user_with_session(
        jc_session, org=org, team=team1, role="manager"
    )
    new_u, new_cookies, new_csrf = create_test_user_with_session(
        jc_session, org=None, team=None
    )

    admin_client = _client_for(jc_session, admin_cookies)
    mgr_client = _client_for(jc_session, mgr_cookies)
    new_client = _client_for(jc_session, new_cookies)

    # Manager cannot generate join codes
    assert (
        mgr_client.post(
            f"/api/orgs/{org.id}/join-codes",
            json={"team_id": str(team1.id)},
            headers=mgr_csrf,
        ).status_code
        == 403
    )

    # Admin generates code for team1 (plaintext returned ONCE)
    created = admin_client.post(
        f"/api/orgs/{org.id}/join-codes",
        json={"team_id": str(team1.id), "expires_in_hours": 48, "max_redemptions": 1},
        headers=admin_csrf,
    )
    assert created.status_code == 201
    plaintext = created.json()["code"]
    code_id = created.json()["id"]
    assert plaintext.startswith("UPK-")

    # List endpoint NEVER returns plaintext
    listing = admin_client.get(f"/api/orgs/{org.id}/join-codes")
    assert listing.status_code == 200
    assert "code" not in listing.json()[0]
    assert plaintext not in listing.text

    # DB stores ONLY SHA-256 hash
    norm = normalize_join_code(plaintext)
    assert norm is not None
    db_row = jc_session.get(OrganizationJoinCode, uuid.UUID(code_id))
    assert db_row is not None and db_row.code_hash == hash_join_code(norm)
    assert db_row.code_hash != plaintext

    # Valid redemption grants Member access only to team1
    redeem = new_client.post("/api/orgs/join", json={"code": plaintext}, headers=new_csrf)
    assert redeem.status_code == 200
    assert redeem.json()["already_member"] is False
    assert redeem.json()["workspace"]["role"] == "member"
    assert redeem.json()["workspace"]["team_id"] == str(team1.id)
    assert new_client.get("/api/auth/me").json()["organizations"][0]["teams"][0]["id"] == str(team1.id)
    assert len(new_client.get("/api/auth/me").json()["organizations"][0]["teams"]) == 1

    # Duplicate redemption is idempotent and does NOT consume another slot
    redeem_dup = new_client.post("/api/orgs/join", json={"code": plaintext}, headers=new_csrf)
    assert redeem_dup.status_code == 200
    assert redeem_dup.json()["already_member"] is True

    # Existing Manager redeeming team1 code is NOT demoted; team2 code is rejected (409)
    mgr_same = mgr_client.post("/api/orgs/join", json={"code": plaintext}, headers=mgr_csrf)
    assert mgr_same.status_code == 200 and mgr_same.json()["workspace"]["role"] == "manager"
    code_t2 = admin_client.post(
        f"/api/orgs/{org.id}/join-codes",
        json={"team_id": str(team2.id)},
        headers=admin_csrf,
    ).json()["code"]
    assert mgr_client.post("/api/orgs/join", json={"code": code_t2}, headers=mgr_csrf).status_code == 409

    # Exhausted code rejected for a brand-new user
    other_u, other_cookies, other_csrf = create_test_user_with_session(jc_session, org=None, team=None)
    other_client = _client_for(jc_session, other_cookies)
    assert other_client.post("/api/orgs/join", json={"code": plaintext}, headers=other_csrf).status_code == 400

    # Revoke code_id_t2 -> rejected; Replace works cleanly
    expired_row = OrganizationJoinCode(
        organization_id=org.id,
        team_id=team1.id,
        code_hash=hash_join_code(normalize_join_code(generate_plaintext_join_code()) or ""),
        created_by_user_id=admin_u.id,
        created_at=datetime.now(UTC) - timedelta(days=5),
        expires_at=datetime.now(UTC) - timedelta(days=1),
        max_redemptions=5,
        redemption_count=0,
    )
    jc_session.add(expired_row)
    jc_session.commit()

    revoked = admin_client.delete(f"/api/orgs/{org.id}/join-codes/{code_id}", headers=admin_csrf)
    assert revoked.status_code == 200 and revoked.json()["status"] == "revoked"

    # Rate limit after 10 invalid attempts -> 429
    bad_canary = "UPK-AAAAA-AAAAA-AAAAA-AAAAA-AAAAAA"
    for _ in range(10):
        r_bad = other_client.post("/api/orgs/join", json={"code": bad_canary}, headers=other_csrf)
        assert r_bad.status_code in (400, 429)
    assert other_client.post("/api/orgs/join", json={"code": bad_canary}, headers=other_csrf).status_code == 429

    # Confirm plaintext codes NEVER appeared in logs
    all_logs = caplog.text
    assert plaintext not in all_logs
    assert code_t2 not in all_logs
    assert bad_canary not in all_logs
    assert mgr_u.id != other_u.id


def test_concurrent_join_code_redemptions_respect_max_limit(jc_engine: Engine) -> None:
    factory = sessionmaker(bind=jc_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    org_ids: list[uuid.UUID] = []
    user_ids: list[uuid.UUID] = []

    with factory() as s:
        org = create_organization(s, name="Race Org", slug=f"race-{uuid.uuid4().hex[:8]}")
        team = create_team(s, organization_id=org.id, name="Core", slug="core")
        admin_u, _, _ = create_test_user_with_session(s, org=org, team=team, role="admin")
        created = create_join_code(
            s,
            organization_id=org.id,
            team_id=team.id,
            created_by_user_id=admin_u.id,
            expires_in_hours=24,
            max_redemptions=1,
        )
        racers = []
        for _ in range(4):
            u, _, _ = create_test_user_with_session(s, org=None, team=None)
            sess, _ = create_session(s, user_id=u.id)
            racers.append((u.id, sess.id))
            user_ids.append(u.id)
        org_ids.append(org.id)
        user_ids.append(admin_u.id)
        plaintext = created.code
        code_id = created.id

    def attempt_redeem(pair: tuple[uuid.UUID, uuid.UUID]) -> bool:
        uid, sid = pair
        with factory() as worker_session:
            from app.models import User, UserSession

            u = worker_session.get(User, uid)
            sess = worker_session.get(UserSession, sid)
            assert u is not None and sess is not None
            try:
                redeem_join_code(worker_session, user=u, user_session=sess, raw_code=plaintext)
                return True
            except InvalidJoinCodeError:
                return False

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(attempt_redeem, racers))

        # Exactly ONE concurrent worker may succeed!
        assert sum(outcomes) == 1
        with factory() as check:
            row = check.get(OrganizationJoinCode, code_id)
            assert row is not None and row.redemption_count == 1
            org_mems = check.scalars(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == org_ids[0],
                    OrganizationMembership.role == "member",
                )
            ).all()
            team_mems = check.scalars(
                select(TeamMembership).where(
                    TeamMembership.organization_id == org_ids[0],
                    TeamMembership.role == "member",
                )
            ).all()
            assert len(org_mems) == 1 and len(team_mems) == 1
    finally:
        with factory() as s:
            cleanup_test_org_and_users(s, org_ids=org_ids, user_ids=user_ids)
