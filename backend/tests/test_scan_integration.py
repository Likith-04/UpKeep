import uuid
from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.session import (
    assert_safe_test_database_url,
    create_db_engine,
    get_db,
    verify_connected_test_database,
)
from app.main import create_app
from app.models import (
    Dependency,
    PackageMetadata,
    RawApiResponse,
    RepositoryHealth,
    ScanRun,
    Vulnerability,
)
from app.repositories import create_dependency, create_organization, create_scan_run, create_team
from app.services.scan_service import ScanAlreadyInProgressError, execute_dependency_scan
from tests.auth_helpers import cleanup_test_org_and_users, create_test_user_with_session

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

pytestmark = [pytest.mark.integration, pytest.mark.api]


def _cleanup_org(session_factory: sessionmaker[Session], org_id: uuid.UUID) -> None:
    """Clean up test org in strict child->parent order (respects ON DELETE RESTRICT)."""
    with session_factory() as s:
        dep_ids = list(
            s.scalars(select(Dependency.id).where(Dependency.organization_id == org_id)).all()
        )
        if dep_ids:
            scan_ids = list(
                s.scalars(select(ScanRun.id).where(ScanRun.dependency_id.in_(dep_ids))).all()
            )
            if scan_ids:
                for model in (RawApiResponse, PackageMetadata, Vulnerability, RepositoryHealth):
                    s.execute(
                        text(f"DELETE FROM {model.__tablename__} WHERE scan_run_id = ANY(:ids)"),
                        {"ids": scan_ids},
                    )
                s.execute(
                    text("DELETE FROM scan_runs WHERE id = ANY(:ids)"),
                    {"ids": scan_ids},
                )
            s.execute(
                text("DELETE FROM dependencies WHERE id = ANY(:ids)"),
                {"ids": dep_ids},
            )
        s.execute(text("DELETE FROM teams WHERE organization_id = :id"), {"id": org_id})
        s.execute(text("DELETE FROM organizations WHERE id = :id"), {"id": org_id})
        s.commit()


@pytest.fixture(scope="module")
def scan_env() -> Generator[tuple[Engine, sessionmaker[Session]], None, None]:
    if not settings.TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is required for scan integration tests.")
    assert_safe_test_database_url(
        settings.TEST_DATABASE_URL,
        dev_database_url=settings.DATABASE_URL,
    )
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "database" / "migrations"))
    cfg.cmd_opts = type("CmdOpts", (), {"x": ["target=test"]})()
    command.upgrade(cfg, "head")

    engine = create_db_engine(settings.TEST_DATABASE_URL, pool_size=2, max_overflow=2)
    with engine.connect() as conn:
        verify_connected_test_database(conn)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        yield engine, factory
    finally:
        engine.dispose()


def _seed_workspace(
    factory: sessionmaker[Session],
    *,
    org_slug: str,
    team_slug: str,
    package_name: str = "Pillow",
    norm_name: str = "pillow",
    installed_version: str = "9.0.0",
    canonical_version: str = "9",
) -> tuple[uuid.UUID, Dependency]:
    with factory() as s:
        org = create_organization(s, name=org_slug, slug=org_slug)
        team = create_team(s, organization_id=org.id, name=team_slug, slug=team_slug)
        dep = create_dependency(
            s,
            organization_id=org.id,
            team_id=team.id,
            package_name=package_name,
            normalized_package_name=norm_name,
            installed_version=installed_version,
            canonical_version=canonical_version,
        )
        s.commit()
        return org.id, dep


def _mock_transport_all_ok(req: httpx.Request) -> httpx.Response:
    url = str(req.url)
    if "pypi.org" in url:
        return httpx.Response(
            200,
            json={
                "info": {
                    "version": "11.0.0",
                    "summary": "Imaging library",
                    "project_urls": {"Source": "https://github.com/python-pillow/Pillow"},
                },
                "releases": {"11.0.0": [{"upload_time_iso_8601": "2026-10-01T00:00:00Z"}]},
            },
        )
    if "api.osv.dev" in url:
        return httpx.Response(
            200,
            json={
                "vulns": [
                    {
                        "id": "GHSA-mock-0001",
                        "summary": "Mock vulnerability",
                        "database_specific": {"severity": "HIGH"},
                    }
                ]
            },
        )
    if "api.github.com" in url:
        return httpx.Response(
            200,
            json={
                "html_url": "https://github.com/python-pillow/Pillow",
                "stargazers_count": 12000,
                "forks_count": 2100,
                "open_issues_count": 90,
                "pushed_at": "2026-12-10T00:00:00Z",
                "archived": False,
            },
        )
    return httpx.Response(404)


def test_complete_scan_persists_raw_and_normalized_separately(
    scan_env: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = scan_env
    slug = f"scan-ok-{uuid.uuid4().hex[:8]}"
    org_id, dep = _seed_workspace(factory, org_slug=slug, team_slug="core")
    try:
        with httpx.Client(transport=httpx.MockTransport(_mock_transport_all_ok)) as client:
            result = execute_dependency_scan(
                dependency=dep,
                session_factory=factory,
                http_client=client,
            )

        assert result.status == "completed"
        assert result.error_summary is None
        assert result.metadata is not None and result.metadata.latest_version == "11.0.0"
        assert len(result.vulnerabilities) == 1
        assert result.vulnerabilities[0].advisory_id == "GHSA-mock-0001"
        assert result.repository_health is not None and result.repository_health.archived is False
        assert result.health_indicators.security == "vulnerabilities_detected"
        assert result.health_indicators.version_freshness == "update_available"
        assert result.health_indicators.overall_indicator == "needs_attention"
        # Public scan response must NOT expose raw_json payloads.
        assert "raw_json" not in result.model_dump()

        # Verify raw JSONB rows stored separately in PostgreSQL.
        with factory() as s:
            raws = list(s.scalars(select(RawApiResponse).where(RawApiResponse.scan_run_id == result.id)).all())
            assert {r.provider for r in raws} == {"pypi", "osv", "github"}
            assert all(r.success is True and isinstance(r.response_json, dict) for r in raws)
    finally:
        _cleanup_org(factory, org_id)


def test_partial_scan_when_osv_fails_keeps_security_unknown(
    scan_env: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = scan_env
    slug = f"scan-part-{uuid.uuid4().hex[:8]}"
    org_id, dep = _seed_workspace(factory, org_slug=slug, team_slug="core")

    def handler(req: httpx.Request) -> httpx.Response:
        if "api.osv.dev" in str(req.url):
            raise httpx.ReadTimeout("timeout")
        return _mock_transport_all_ok(req)

    try:
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = execute_dependency_scan(
                dependency=dep,
                session_factory=factory,
                http_client=client,
            )

        assert result.status == "partial"
        assert result.metadata is not None
        assert result.repository_health is not None
        # Critical rule: failed OSV must NEVER look like 0 vulnerabilities!
        assert result.health_indicators.security == "unknown"
        assert result.health_indicators.vulnerability_count is None
        assert result.health_indicators.overall_indicator == "incomplete_assessment"
    finally:
        _cleanup_org(factory, org_id)


def test_scan_without_github_repo_is_completed_with_not_applicable(
    scan_env: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = scan_env
    slug = f"scan-nogh-{uuid.uuid4().hex[:8]}"
    org_id, dep = _seed_workspace(factory, org_slug=slug, team_slug="core")

    def handler(req: httpx.Request) -> httpx.Response:
        if "pypi.org" in str(req.url):
            return httpx.Response(200, json={"info": {"version": "9.0.0", "project_urls": {}}, "releases": {}})
        if "api.osv.dev" in str(req.url):
            return httpx.Response(200, json={})
        raise AssertionError("GitHub should not have been called")

    try:
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = execute_dependency_scan(
                dependency=dep,
                session_factory=factory,
                http_client=client,
            )

        assert result.status == "completed"
        gh = next(p for p in result.provider_statuses if p.provider == "github")
        assert gh.status == "not_applicable"
        assert result.repository_health is None
        assert result.health_indicators.repository_maintenance == "unknown"
        assert result.health_indicators.overall_indicator == "incomplete_assessment"

        with factory() as s:
            providers = set(
                s.scalars(select(RawApiResponse.provider).where(RawApiResponse.scan_run_id == result.id)).all()
            )
            assert providers == {"pypi", "osv"}
    finally:
        _cleanup_org(factory, org_id)


def test_failed_scan_when_all_providers_fail(
    scan_env: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = scan_env
    slug = f"scan-fail-{uuid.uuid4().hex[:8]}"
    org_id, dep = _seed_workspace(factory, org_slug=slug, team_slug="core")

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    try:
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = execute_dependency_scan(
                dependency=dep,
                session_factory=factory,
                http_client=client,
            )

        assert result.status == "failed"
        assert result.metadata is None
        assert result.repository_health is None
        assert result.vulnerabilities == []
        assert result.health_indicators.security == "unknown"
    finally:
        _cleanup_org(factory, org_id)


def test_overlapping_scan_is_blocked_by_partial_unique_index(
    scan_env: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = scan_env
    slug = f"scan-lock-{uuid.uuid4().hex[:8]}"
    org_id, dep = _seed_workspace(factory, org_slug=slug, team_slug="core")
    try:
        with factory() as s:
            create_scan_run(s, dependency_id=dep.id, status="running")
            s.commit()

        with httpx.Client(transport=httpx.MockTransport(_mock_transport_all_ok)) as client:
            with pytest.raises(ScanAlreadyInProgressError):
                execute_dependency_scan(
                    dependency=dep,
                    session_factory=factory,
                    http_client=client,
                )
    finally:
        _cleanup_org(factory, org_id)


def test_scan_api_routes_history_latest_and_workspace_isolation(
    scan_env: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = scan_env
    slug = f"scan-api-{uuid.uuid4().hex[:8]}"
    other_slug = f"scan-other-{uuid.uuid4().hex[:8]}"
    org_id, dep = _seed_workspace(factory, org_slug=slug, team_slug="default")
    other_org_id, other_dep = _seed_workspace(factory, org_slug=other_slug, team_slug="default")

    with factory() as s:
        from app.models import Organization, Team

        org = s.get(Organization, org_id)
        team = s.get(Team, dep.team_id)
        assert org is not None and team is not None
        user, cookies, csrf = create_test_user_with_session(s, org=org, team=team, role="manager")
        user_id = user.id

    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    client.cookies.update(cookies)

    try:
        with (
            patch("app.services.scan_service.get_session_factory", return_value=factory),
            patch(
                "app.services.scan_service.build_http_client",
                side_effect=lambda: httpx.Client(transport=httpx.MockTransport(_mock_transport_all_ok)),
            ),
        ):
            assert client.get(f"/api/dependencies/{dep.id}/scans/latest").status_code == 404

            s1 = client.post(f"/api/dependencies/{dep.id}/scans", headers=csrf)
            assert s1.status_code == 201
            s2 = client.post(f"/api/dependencies/{dep.id}/scans", headers=csrf)
            assert s2.status_code == 201
            assert s1.json()["id"] != s2.json()["id"]

            hist = client.get(f"/api/dependencies/{dep.id}/scans?limit=1&offset=0")
            assert hist.status_code == 200
            assert hist.json()["total"] == 2
            assert hist.json()["items"][0]["id"] == s2.json()["id"]

            latest = client.get(f"/api/dependencies/{dep.id}/scans/latest")
            assert latest.status_code == 200
            assert latest.json()["id"] == s2.json()["id"]

            detail = client.get(f"/api/dependencies/{dep.id}/scans/{s1.json()['id']}")
            assert detail.status_code == 200
            assert detail.json()["id"] == s1.json()["id"]

            assert client.get(f"/api/dependencies/{dep.id}/scans/not-a-uuid").status_code == 422

            assert client.get(f"/api/dependencies/{other_dep.id}/scans/latest").status_code == 404
            assert client.post(f"/api/dependencies/{other_dep.id}/scans", headers=csrf).status_code == 404
    finally:
        with factory() as s:
            cleanup_test_org_and_users(s, org_ids=[org_id, other_org_id], user_ids=[user_id])
