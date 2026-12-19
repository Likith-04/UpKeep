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
from app.repositories import create_dependency, create_organization, create_team

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

pytestmark = [pytest.mark.integration, pytest.mark.api]


def _cleanup_org(factory: sessionmaker[Session], org_id: uuid.UUID) -> None:
    with factory() as s:
        dep_ids = list(s.scalars(select(Dependency.id).where(Dependency.organization_id == org_id)).all())
        if dep_ids:
            scan_ids = list(s.scalars(select(ScanRun.id).where(ScanRun.dependency_id.in_(dep_ids))).all())
            if scan_ids:
                for model in (RawApiResponse, PackageMetadata, Vulnerability, RepositoryHealth):
                    s.execute(text(f"DELETE FROM {model.__tablename__} WHERE scan_run_id = ANY(:ids)"), {"ids": scan_ids})
                s.execute(text("DELETE FROM scan_runs WHERE id = ANY(:ids)"), {"ids": scan_ids})
            s.execute(text("DELETE FROM dependencies WHERE id = ANY(:ids)"), {"ids": dep_ids})
        s.execute(text("DELETE FROM teams WHERE organization_id = :id"), {"id": org_id})
        s.execute(text("DELETE FROM organizations WHERE id = :id"), {"id": org_id})
        s.commit()


@pytest.fixture(scope="module")
def ws_env() -> Generator[tuple[Engine, sessionmaker[Session]], None, None]:
    assert_safe_test_database_url(settings.TEST_DATABASE_URL, dev_database_url=settings.DATABASE_URL)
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


def _mock_providers(req: httpx.Request) -> httpx.Response:
    url = str(req.url)
    if "no-such-pkg" in url and "pypi.org" in url:
        return httpx.Response(404, text="not found")
    if "no-such-pkg" in url and "api.osv.dev" in url:
        return httpx.Response(200, json={})
    if "pypi.org/pypi/pillow" in url:
        return httpx.Response(
            200,
            json={
                "info": {
                    "version": "13.0.0",
                    "summary": "Imaging library",
                    "project_urls": {"Source": "https://github.com/python-pillow/Pillow"},
                },
                "releases": {},
            },
        )
    if "api.osv.dev" in url:
        body = req.content.decode()
        if "pillow" in body:
            return httpx.Response(
                200,
                json={
                    "vulns": [
                        {"id": "GHSA-ws-high", "summary": "High vuln", "database_specific": {"severity": "HIGH"}},
                        {"id": "GHSA-ws-unk", "summary": "No severity"},
                    ]
                },
            )
        return httpx.Response(200, json={})
    if "api.github.com" in url:
        return httpx.Response(
            200,
            json={
                "html_url": "https://github.com/python-pillow/Pillow",
                "stargazers_count": 14000,
                "forks_count": 2700,
                "open_issues_count": 100,
                "pushed_at": "2026-12-10T00:00:00Z",
                "archived": False,
            },
        )
    return httpx.Response(404)


def test_workspace_summary_security_activity_and_filters(
    ws_env: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, factory = ws_env
    slug = f"ws-test-{uuid.uuid4().hex[:8]}"
    other_slug = f"ws-other-{uuid.uuid4().hex[:8]}"
    with factory() as s:
        org = create_organization(s, name="WS Org", slug=slug)
        team = create_team(s, organization_id=org.id, name="Core", slug="core")
        d_pillow = create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="Pillow", normalized_package_name="pillow", installed_version="9.0.0", canonical_version="9",
        )
        d_missing = create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="no-such-pkg", normalized_package_name="no-such-pkg", installed_version="1.0.0", canonical_version="1",
        )
        create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="click", normalized_package_name="click", installed_version="8.1.7", canonical_version="8.1.7",
        )
        other_org = create_organization(s, name="Other", slug=other_slug)
        other_team = create_team(s, organization_id=other_org.id, name="OtherT", slug="core")
        create_dependency(
            s, organization_id=other_org.id, team_id=other_team.id,
            package_name="secret-pkg", normalized_package_name="secret-pkg", installed_version="1.0.0", canonical_version="1",
        )
        org_id, other_org_id = org.id, other_org.id
        s.commit()

    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    try:
        with (
            patch.object(settings, "APP_ENV", "test"),
            patch.object(settings, "DEV_WORKSPACE_ORG_SLUG", slug),
            patch.object(settings, "DEV_WORKSPACE_TEAM_SLUG", "core"),
            patch("app.services.scan_service.get_session_factory", return_value=factory),
            patch(
                "app.services.scan_service.build_http_client",
                side_effect=lambda: httpx.Client(transport=httpx.MockTransport(_mock_providers)),
            ),
        ):
            assert client.post(f"/api/dependencies/{d_pillow.id}/scans").status_code == 201
            r_miss = client.post(f"/api/dependencies/{d_missing.id}/scans")
            assert r_miss.status_code == 201
            # Nonexistent package with empty OSV response MUST report unknown security, NOT clean!
            assert r_miss.json()["health_indicators"]["security"] == "unknown"
            assert r_miss.json()["health_indicators"]["vulnerability_count"] is None
            assert r_miss.json()["health_indicators"]["overall_indicator"] == "incomplete_assessment"
            pypi_status = next(p for p in r_miss.json()["provider_statuses"] if p["provider"] == "pypi")
            assert pypi_status["status"] == "not_found"

            # Summary endpoint (excludes other_org)
            summary = client.get("/api/workspace/summary")
            assert summary.status_code == 200
            sd = summary.json()
            assert sd["total_dependencies"] == 3
            assert sd["with_known_vulnerabilities"] == 1
            assert sd["requiring_attention"] == 1
            assert sd["updates_available"] == 1
            assert sd["incomplete_assessments"] == 1
            assert sd["never_scanned"] == 1
            assert sd["osv_clean_verified"] == 0
            assert len(sd["recent_scans"]) == 2

            # Enriched list + search + filter
            filt_vuln = client.get("/api/dependencies?status=vulnerable")
            assert filt_vuln.status_code == 200
            assert [i["normalized_package_name"] for i in filt_vuln.json()["items"]] == ["pillow"]
            assert filt_vuln.json()["items"][0]["latest_scan"]["vulnerability_count"] == 2

            search = client.get("/api/dependencies?search=cli")
            assert search.status_code == 200
            assert [i["normalized_package_name"] for i in search.json()["items"]] == ["click"]
            assert search.json()["items"][0]["latest_scan"] is None

            # Security findings + UNKNOWN severity filter
            sec = client.get("/api/workspace/security")
            assert sec.status_code == 200
            assert sec.json()["total"] == 2
            sec_unk = client.get("/api/workspace/security?severity=UNKNOWN")
            assert sec_unk.status_code == 200
            assert [i["advisory_id"] for i in sec_unk.json()["items"]] == ["GHSA-ws-unk"]

            # Activity endpoint + status filter
            act = client.get("/api/workspace/activity")
            assert act.status_code == 200
            assert act.json()["total"] == 2
            act_partial = client.get("/api/workspace/activity?status=partial")
            assert act_partial.status_code == 200
            assert act_partial.json()["total"] == 1
            assert act_partial.json()["items"][0]["normalized_package_name"] == "no-such-pkg"

        # Fail closed in production
        with patch.object(settings, "APP_ENV", "production"):
            assert client.get("/api/workspace/summary").status_code == 403
            assert client.get("/api/workspace/security").status_code == 403
            assert client.get("/api/workspace/activity").status_code == 403
    finally:
        _cleanup_org(factory, org_id)
        _cleanup_org(factory, other_org_id)
