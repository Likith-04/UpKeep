import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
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
    verify_connected_test_database,
)
from app.main import create_app
from app.models import Organization, ScanRun
from app.repositories import create_dependency, create_organization, create_scan_run, create_team
from app.services.providers.osv_provider import fetch_osv_vulnerabilities
from app.services.scan_service import recover_stale_scans
from app.services.scheduler_service import run_scheduled_scans
from tests.auth_helpers import cleanup_test_org_and_users

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

pytestmark = [pytest.mark.integration]


@pytest.fixture(scope="module")
def sched_factory() -> Generator[sessionmaker[Session], None, None]:
    if not settings.TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is required for scheduler/recovery tests.")
    assert_safe_test_database_url(settings.TEST_DATABASE_URL, dev_database_url=settings.DATABASE_URL)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "database" / "migrations"))
    cfg.cmd_opts = type("CmdOpts", (), {"x": ["target=test"]})()
    command.upgrade(cfg, "head")
    engine: Engine = create_db_engine(settings.TEST_DATABASE_URL, pool_size=2, max_overflow=2)
    with engine.connect() as conn:
        verify_connected_test_database(conn)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def test_stale_scan_recovery_preserves_healthy_and_completed(
    sched_factory: sessionmaker[Session],
) -> None:
    slug = f"stale-{uuid.uuid4().hex[:8]}"
    with sched_factory() as s:
        org = create_organization(s, name="Stale Org", slug=slug)
        team = create_team(s, organization_id=org.id, name="Core", slug="core")
        d_stale = create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="pkg-stale", normalized_package_name="pkg-stale",
            installed_version="1.0.0", canonical_version="1",
        )
        d_fresh = create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="pkg-fresh", normalized_package_name="pkg-fresh",
            installed_version="1.0.0", canonical_version="1",
        )
        d_done = create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="pkg-done", normalized_package_name="pkg-done",
            installed_version="1.0.0", canonical_version="1",
        )
        old_time = datetime.now(UTC) - timedelta(minutes=30)
        stale_scan = ScanRun(dependency_id=d_stale.id, status="running", started_at=old_time)
        fresh_scan = ScanRun(dependency_id=d_fresh.id, status="running", started_at=datetime.now(UTC))
        done_scan = ScanRun(
            dependency_id=d_done.id, status="completed", started_at=old_time,
            completed_at=old_time + timedelta(seconds=2),
        )
        s.add_all([stale_scan, fresh_scan, done_scan])
        s.commit()
        org_id, stale_id, fresh_id, done_id = org.id, stale_scan.id, fresh_scan.id, done_scan.id

    try:
        recovered = recover_stale_scans(session_factory=sched_factory, stale_after_minutes=10)
        assert recovered >= 1

        with sched_factory() as s:
            r_stale = s.get(ScanRun, stale_id)
            r_fresh = s.get(ScanRun, fresh_id)
            r_done = s.get(ScanRun, done_id)
            assert r_stale is not None and r_stale.status == "failed" and r_stale.completed_at is not None
            assert r_fresh is not None and r_fresh.status == "running"
            assert r_done is not None and r_done.status == "completed"
    finally:
        with sched_factory() as s:
            cleanup_test_org_and_users(s, org_ids=[org_id], user_ids=[])


def test_scheduler_respects_interval_batch_size_and_active_lock(
    sched_factory: sessionmaker[Session],
) -> None:
    slug = f"sched-{uuid.uuid4().hex[:8]}"
    with sched_factory() as s:
        org = Organization(name="Sched Org", slug=slug, scan_interval_hours=12)
        s.add(org)
        s.flush()
        team = create_team(s, organization_id=org.id, name="Core", slug="core")
        d_never = create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="pkg-never", normalized_package_name="pkg-never",
            installed_version="1.0.0", canonical_version="1",
        )
        d_recent = create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="pkg-recent", normalized_package_name="pkg-recent",
            installed_version="1.0.0", canonical_version="1",
        )
        d_active = create_dependency(
            s, organization_id=org.id, team_id=team.id,
            package_name="pkg-active", normalized_package_name="pkg-active",
            installed_version="1.0.0", canonical_version="1",
        )
        s.add(
            ScanRun(
                dependency_id=d_recent.id,
                status="completed",
                started_at=datetime.now(UTC) - timedelta(hours=1),
                completed_at=datetime.now(UTC) - timedelta(hours=1) + timedelta(seconds=1),
            )
        )
        create_scan_run(s, dependency_id=d_active.id, status="running")
        s.commit()
        org_id, never_id, recent_id, active_id = org.id, d_never.id, d_recent.id, d_active.id

    def mock_handler(req: httpx.Request) -> httpx.Response:
        if "pypi.org" in str(req.url):
            return httpx.Response(200, json={"info": {"version": "1.0.0", "project_urls": {}}, "releases": {}})
        if "api.osv.dev" in str(req.url):
            return httpx.Response(200, json={})
        return httpx.Response(404)

    try:
        with httpx.Client(transport=httpx.MockTransport(mock_handler)) as http_client:
            summary = run_scheduled_scans(
                session_factory=sched_factory,
                http_client=http_client,
                batch_size=5,
                stale_timeout_minutes=10,
            )
        assert summary["completed"] >= 1
        with sched_factory() as s:
            never_scans = s.query(ScanRun).filter(ScanRun.dependency_id == never_id).all()
            recent_scans = s.query(ScanRun).filter(ScanRun.dependency_id == recent_id).all()
            active_scans = s.query(ScanRun).filter(ScanRun.dependency_id == active_id).all()
            assert len(never_scans) == 1 and never_scans[0].status == "completed"
            assert len(recent_scans) == 1  # Not re-scanned within interval
            assert len(active_scans) == 1 and active_scans[0].status == "running"
    finally:
        with sched_factory() as s:
            cleanup_test_org_and_users(s, org_ids=[org_id], user_ids=[])


def test_internal_scheduler_endpoint_security() -> None:
    app = create_app()
    client = TestClient(app)

    with patch.object(settings, "SCHEDULER_SECRET", None):
        assert client.post("/api/internal/scans/run").status_code == 503

    with patch.object(settings, "SCHEDULER_SECRET", "top-secret-sched"):
        assert client.post("/api/internal/scans/run").status_code == 403
        assert (
            client.post("/api/internal/scans/run", headers={"X-Scheduler-Secret": "wrong"}).status_code
            == 403
        )
        with patch("app.api.routes.internal.run_scheduled_scans", return_value={"selected": 0, "completed": 0}):
            ok = client.post(
                "/api/internal/scans/run",
                headers={"X-Scheduler-Secret": "top-secret-sched"},
            )
            assert ok.status_code == 200
            assert ok.json() == {"selected": 0, "completed": 0}


def test_osv_provider_follows_bounded_next_page_token() -> None:
    calls: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(req.content.decode())
        calls.append(body)
        if "page_token" not in body:
            return httpx.Response(
                200,
                json={"vulns": [{"id": "GHSA-page-1", "summary": "First"}], "next_page_token": "tok-2"},
            )
        return httpx.Response(
            200,
            json={"vulns": [{"id": "GHSA-page-2", "summary": "Second"}]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result, vulns = fetch_osv_vulnerabilities(client, "pillow", "9.0.0")

    assert result.success is True
    assert vulns is not None
    assert [v.advisory_id for v in vulns] == ["GHSA-page-1", "GHSA-page-2"]
    assert len(calls) == 2 and calls[1]["page_token"] == "tok-2"


def test_osv_provider_fails_closed_when_pagination_limit_exceeded() -> None:
    def infinite_pages(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"vulns": [{"id": "GHSA-loop"}], "next_page_token": "again"})

    with httpx.Client(transport=httpx.MockTransport(infinite_pages)) as client:
        result, vulns = fetch_osv_vulnerabilities(client, "pillow", "9.0.0")

    assert result.success is False
    assert result.status == "invalid_response"
    assert vulns is None
