import uuid
from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.session import (
    assert_safe_test_database_url,
    create_db_engine,
    get_db,
    verify_connected_test_database,
)
from app.main import create_app
from app.repositories import create_dependency, create_organization, create_team
from tests.auth_helpers import create_test_user_with_session

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

pytestmark = [pytest.mark.integration, pytest.mark.api]


@pytest.fixture(scope="module")
def api_engine() -> Generator[Engine, None, None]:
    if not settings.TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is required for API integration tests.")
    assert_safe_test_database_url(
        settings.TEST_DATABASE_URL,
        dev_database_url=settings.DATABASE_URL,
    )
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "database" / "migrations"))
    cfg.cmd_opts = type("CmdOpts", (), {"x": ["target=test"]})()
    command.upgrade(cfg, "head")

    engine = create_db_engine(settings.TEST_DATABASE_URL, pool_size=2, max_overflow=2)
    try:
        with engine.connect() as conn:
            verify_connected_test_database(conn)
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def api_session(api_engine: Engine) -> Generator[Session, None, None]:
    connection = api_engine.connect()
    verify_connected_test_database(connection)
    connection.commit()

    transaction = connection.begin()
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
        transaction.rollback()
        connection.close()


@pytest.fixture
def seeded_api_client(api_session: Session) -> Generator[tuple[TestClient, dict[str, str]], None, None]:
    org = create_organization(api_session, name="Local Workspace", slug=f"local-{uuid.uuid4().hex[:8]}")
    team = create_team(api_session, organization_id=org.id, name="Default", slug="default")
    _user, cookies, csrf_headers = create_test_user_with_session(
        api_session, org=org, team=team, role="admin"
    )

    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield api_session

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    client.cookies.update(cookies)
    yield client, csrf_headers


def test_liveness_stays_200_even_when_readiness_fails() -> None:
    app = create_app()
    client = TestClient(app)
    with patch("app.api.routes.health.check_database_readiness", return_value=False):
        live = client.get("/api/health")
        ready = client.get("/api/health/ready")

    assert live.status_code == 200
    assert live.json()["status"] == "healthy"
    assert ready.status_code == 503
    assert ready.json() == {"status": "not_ready", "database": "unavailable"}
    assert "password" not in ready.text.lower()
    assert "postgresql" not in ready.text.lower()


def test_readiness_returns_200_against_real_postgres(api_engine: Engine) -> None:
    app = create_app()
    client = TestClient(app)
    with patch("app.database.session.get_engine", return_value=api_engine):
        ready = client.get("/api/health/ready")

    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "database": "connected"}


def test_register_list_retrieve_and_pagination(
    seeded_api_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, csrf = seeded_api_client
    empty = client.get("/api/dependencies")
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}

    r1 = client.post(
        "/api/dependencies",
        json={"package_name": "Pillow", "installed_version": "9.0.0"},
        headers=csrf,
    )
    assert r1.status_code == 201
    b1 = r1.json()
    assert b1["package_name"] == "Pillow"
    assert b1["normalized_package_name"] == "pillow"
    assert b1["installed_version"] == "9.0.0"
    assert b1["canonical_version"] == "9"

    r2 = client.post(
        "/api/dependencies",
        json={"package_name": "Click", "installed_version": "8.1.7"},
        headers=csrf,
    )
    r3 = client.post(
        "/api/dependencies",
        json={"package_name": "HTTPX", "installed_version": "0.28.0"},
        headers=csrf,
    )
    assert r2.status_code == 201 and r3.status_code == 201

    page1 = client.get("/api/dependencies?limit=2&offset=0")
    assert page1.status_code == 200
    p1 = page1.json()
    assert p1["total"] == 3
    assert [i["normalized_package_name"] for i in p1["items"]] == ["click", "httpx"]

    page2 = client.get("/api/dependencies?limit=2&offset=2")
    assert page2.status_code == 200
    assert [i["normalized_package_name"] for i in page2.json()["items"]] == ["pillow"]

    assert client.get("/api/dependencies?limit=101").status_code == 422

    detail = client.get(f"/api/dependencies/{b1['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == b1["id"]

    assert client.get(f"/api/dependencies/{uuid.uuid4()}").status_code == 404
    assert client.get("/api/dependencies/not-a-uuid").status_code == 422


def test_duplicate_and_equivalent_registrations_return_409(
    seeded_api_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, csrf = seeded_api_client
    first = client.post(
        "/api/dependencies",
        json={"package_name": "My_Package", "installed_version": "1.0.0"},
        headers=csrf,
    )
    assert first.status_code == 201

    dup_name = client.post(
        "/api/dependencies",
        json={"package_name": "my.package", "installed_version": "1.0.0"},
        headers=csrf,
    )
    dup_ver = client.post(
        "/api/dependencies",
        json={"package_name": "MY-PACKAGE", "installed_version": "1.0"},
        headers=csrf,
    )
    assert dup_name.status_code == 409
    assert dup_ver.status_code == 409


def test_invalid_inputs_and_extra_tenant_fields_return_422(
    seeded_api_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, csrf = seeded_api_client
    assert (
        client.post(
            "/api/dependencies",
            json={"package_name": "../bad", "installed_version": "1.0.0"},
            headers=csrf,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/dependencies",
            json={"package_name": "pillow", "installed_version": "not-pep440"},
            headers=csrf,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/dependencies",
            json={
                "package_name": "pillow",
                "installed_version": "9.0.0",
                "organization_id": str(uuid.uuid4()),
            },
            headers=csrf,
        ).status_code
        == 422
    )


def test_workspace_scoping_hides_other_workspace_dependencies(
    seeded_api_client: tuple[TestClient, dict[str, str]],
    api_session: Session,
) -> None:
    client, _csrf = seeded_api_client
    other_org = create_organization(api_session, name="Other Org", slug=f"other-{uuid.uuid4().hex[:8]}")
    other_team = create_team(api_session, organization_id=other_org.id, name="Other Team", slug="other-team")
    other_dep = create_dependency(
        api_session,
        organization_id=other_org.id,
        team_id=other_team.id,
        package_name="django",
        normalized_package_name="django",
        installed_version="5.0.0",
        canonical_version="5",
    )

    listing = client.get("/api/dependencies")
    assert listing.status_code == 200
    assert listing.json()["total"] == 0

    detail = client.get(f"/api/dependencies/{other_dep.id}")
    assert detail.status_code == 404


def test_unauthenticated_requests_fail_closed_in_all_environments(api_session: Session) -> None:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield api_session

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)

    for env in ("development", "test", "production"):
        with patch.object(settings, "APP_ENV", env):
            assert client.get("/api/dependencies").status_code == 401
            assert (
                client.post(
                    "/api/dependencies",
                    json={"package_name": "pillow", "installed_version": "9.0.0"},
                ).status_code
                == 401
            )
            assert client.get(f"/api/dependencies/{uuid.uuid4()}").status_code == 401
            assert client.get("/api/workspace/summary").status_code == 401
