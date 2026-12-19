from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.session import (
    assert_safe_test_database_url,
    create_db_engine,
    verify_connected_test_database,
)
from app.models import (
    Organization,
    RawApiResponse,
)
from app.repositories import (
    complete_scan_run,
    create_dependency,
    create_organization,
    create_scan_run,
    create_team,
    get_dependency_for_team,
    list_dependencies_for_team,
    list_scan_runs,
    record_raw_api_response,
    store_package_metadata,
    store_repository_health,
    store_vulnerability,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"
SUMMARY_SQL_PATH = REPO_ROOT / "database" / "queries" / "dependency_summary.sql"

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "organizations",
    "teams",
    "dependencies",
    "scan_runs",
    "raw_api_responses",
    "package_metadata",
    "vulnerabilities",
    "repository_health",
}


def _alembic_test_config() -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(REPO_ROOT / "database" / "migrations"))
    cfg.cmd_opts = type("CmdOpts", (), {"x": ["target=test"]})()
    return cfg


def _get_safe_test_url() -> str:
    if not settings.TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not configured in environment / backend/.env.")
    assert_safe_test_database_url(
        settings.TEST_DATABASE_URL,
        dev_database_url=settings.DATABASE_URL,
    )
    return settings.TEST_DATABASE_URL


@pytest.fixture(scope="module")
def migrated_engine() -> Generator[Engine, None, None]:
    test_url = _get_safe_test_url()
    cfg = _alembic_test_config()

    # Verify incremental upgrade -> downgrade 0001 -> re-upgrade 0002 ONLY on verified upkeep_test.
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0001_initial_schema")
    command.upgrade(cfg, "head")

    engine = create_db_engine(test_url, pool_size=2, max_overflow=2)
    try:
        with engine.connect() as conn:
            verify_connected_test_database(conn)
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(migrated_engine: Engine) -> Generator[Session, None, None]:
    """Provide an isolated SQLAlchemy session rolled back after every test."""
    connection = migrated_engine.connect()
    verify_connected_test_database(connection)
    connection.commit()

    transaction = connection.begin()
    session_factory = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def test_postgres_connectivity_and_schema_tables(migrated_engine: Engine) -> None:
    with migrated_engine.connect() as conn:
        verify_connected_test_database(conn)
        result = conn.execute(text("SELECT current_database(), version()")).one()
        assert result[0] == "upkeep_test"
        assert "PostgreSQL 18" in result[1]

    inspector = inspect(migrated_engine)
    table_names = set(inspector.get_table_names(schema="public"))
    assert EXPECTED_TABLES.issubset(table_names)

    # Confirm redundant dependency_id column was removed from all 4 provider tables.
    for provider_table in (
        "raw_api_responses",
        "package_metadata",
        "vulnerabilities",
        "repository_health",
    ):
        cols = {c["name"]: c for c in inspector.get_columns(provider_table, schema="public")}
        assert "dependency_id" not in cols
        assert cols["scan_run_id"]["nullable"] is False


def test_database_role_is_least_privilege(migrated_engine: Engine) -> None:
    with migrated_engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls
                FROM pg_roles
                WHERE rolname = current_user
                """
            )
        ).one()
    rolsuper, rolcreatedb, rolcreaterole, rolbypassrls = row
    assert rolsuper is False
    assert rolcreatedb is False
    assert rolcreaterole is False
    assert rolbypassrls is False


def test_database_roles_are_isolated_across_dev_and_test() -> None:
    if not settings.DATABASE_URL or not settings.TEST_DATABASE_URL:
        pytest.skip("Both DATABASE_URL and TEST_DATABASE_URL are required.")

    dev_url = make_url(settings.DATABASE_URL)
    test_url = make_url(settings.TEST_DATABASE_URL)

    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(
            host=dev_url.host,
            port=dev_url.port or 5432,
            dbname=dev_url.database,
            user=test_url.username,
            password=test_url.password,
            connect_timeout=5,
        )

    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(
            host=test_url.host,
            port=test_url.port or 5432,
            dbname=test_url.database,
            user=dev_url.username,
            password=dev_url.password,
            connect_timeout=5,
        )


def test_organization_and_team_unique_constraints(db_session: Session) -> None:
    org = create_organization(db_session, name="Acme Engineering", slug="acme")
    create_team(db_session, organization_id=org.id, name="Platform", slug="platform")

    with pytest.raises(IntegrityError):
        create_organization(db_session, name="Acme Duplicate", slug="acme")
    db_session.rollback()

    org = create_organization(db_session, name="Acme Engineering", slug="acme")
    create_team(db_session, organization_id=org.id, name="Platform", slug="platform")
    with pytest.raises(IntegrityError):
        create_team(db_session, organization_id=org.id, name="Platform Dup", slug="platform")
    db_session.rollback()


def test_composite_fk_blocks_cross_organization_team_reference(db_session: Session) -> None:
    org_a = create_organization(db_session, name="Org A", slug="org-a")
    org_b = create_organization(db_session, name="Org B", slug="org-b")
    team_b = create_team(db_session, organization_id=org_b.id, name="Core B", slug="core-b")

    with pytest.raises(IntegrityError):
        create_dependency(
            db_session,
            organization_id=org_a.id,
            team_id=team_b.id,
            package_name="pillow",
            normalized_package_name="pillow",
            installed_version="9.0.0",
            canonical_version="9",
        )
    db_session.rollback()


def test_canonical_uniqueness_within_team_and_independent_across_teams(
    db_session: Session,
) -> None:
    org_a = create_organization(db_session, name="Org Alpha", slug="org-alpha")
    team_a = create_team(db_session, organization_id=org_a.id, name="Team A", slug="team-a")
    org_b = create_organization(db_session, name="Org Beta", slug="org-beta")
    team_b = create_team(db_session, organization_id=org_b.id, name="Team B", slug="team-b")

    dep_a = create_dependency(
        db_session,
        organization_id=org_a.id,
        team_id=team_a.id,
        package_name="My_Package",
        normalized_package_name="my-package",
        installed_version="1.0.0",
        canonical_version="1",
    )
    dep_b = create_dependency(
        db_session,
        organization_id=org_b.id,
        team_id=team_b.id,
        package_name="my.package",
        normalized_package_name="my-package",
        installed_version="1.0",
        canonical_version="1",
    )

    assert dep_a.id != dep_b.id
    assert (
        get_dependency_for_team(
            db_session,
            organization_id=org_a.id,
            team_id=team_a.id,
            dependency_id=dep_b.id,
        )
        is None
    )
    assert [
        d.id
        for d in list_dependencies_for_team(
            db_session,
            organization_id=org_a.id,
            team_id=team_a.id,
        )
    ] == [dep_a.id]

    # Equivalent normalized identity within the same team must fail UNIQUE constraint.
    with pytest.raises(IntegrityError):
        create_dependency(
            db_session,
            organization_id=org_a.id,
            team_id=team_a.id,
            package_name="MY-PACKAGE",
            normalized_package_name="my-package",
            installed_version="1.0",
            canonical_version="1",
        )
    db_session.rollback()


def test_raw_and_processed_separation_and_jsonb_storage(db_session: Session) -> None:
    org = create_organization(db_session, name="Upkeep Org", slug="upkeep-org")
    team = create_team(db_session, organization_id=org.id, name="Backend", slug="backend")
    dep = create_dependency(
        db_session,
        organization_id=org.id,
        team_id=team.id,
        package_name="Pillow",
        normalized_package_name="pillow",
        installed_version="9.0.0",
        canonical_version="9",
    )
    scan = create_scan_run(db_session, dependency_id=dep.id, status="running")

    raw_pypi = record_raw_api_response(
        db_session,
        scan_run_id=scan.id,
        provider="pypi",
        success=True,
        status_code=200,
        response_json={"info": {"name": "Pillow", "version": "11.0.0"}},
    )
    store_package_metadata(
        db_session,
        scan_run_id=scan.id,
        latest_version="11.0.0",
        description="Python Imaging Library (Fork)",
        source_repository_url="https://github.com/python-pillow/Pillow",
        latest_release_date=datetime(2026, 10, 1, tzinfo=UTC),
    )

    record_raw_api_response(
        db_session,
        scan_run_id=scan.id,
        provider="osv",
        success=True,
        status_code=200,
        response_json={"vulns": [{"id": "GHSA-test-0001"}]},
    )
    vuln = store_vulnerability(
        db_session,
        scan_run_id=scan.id,
        advisory_id="GHSA-test-0001",
        summary="Test advisory without severity",
        severity=None,
        affected_ranges=[{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "9.1.0"}]}],
        references=[{"type": "ADVISORY", "url": "https://osv.dev/vulnerability/GHSA-test-0001"}],
    )

    raw_gh = record_raw_api_response(
        db_session,
        scan_run_id=scan.id,
        provider="github",
        success=False,
        status_code=403,
        response_json=None,
        error_message="API rate limit exceeded",
    )

    complete_scan_run(db_session, scan, status="partial", error_summary="GitHub rate limited")

    queried_raw = db_session.scalar(
        select(RawApiResponse).where(RawApiResponse.response_json["info"]["name"].astext == "Pillow")
    )
    assert queried_raw is not None and queried_raw.id == raw_pypi.id
    assert raw_gh.success is False and raw_gh.response_json is None
    assert vuln.severity is None
    assert vuln.affected_ranges[0]["type"] == "ECOSYSTEM"

    scans = list_scan_runs(db_session, dependency_id=dep.id)
    assert len(scans) == 1
    assert scans[0].status == "partial"
    assert scans[0].completed_at is not None


def test_provider_uniqueness_and_check_constraints(db_session: Session) -> None:
    def _seed_scan():
        org = create_organization(db_session, name="Checks Org", slug="checks-org")
        team = create_team(db_session, organization_id=org.id, name="Checks Team", slug="checks-team")
        dep = create_dependency(
            db_session,
            organization_id=org.id,
            team_id=team.id,
            package_name="requests",
            normalized_package_name="requests",
            installed_version="2.31.0",
            canonical_version="2.31",
        )
        return create_scan_run(db_session, dependency_id=dep.id, status="running"), dep

    # 1. success=True without response_json fails CHECK (DEC-019)
    scan, _ = _seed_scan()
    with pytest.raises(IntegrityError):
        record_raw_api_response(
            db_session, scan_run_id=scan.id, provider="pypi", success=True, response_json=None, status_code=200
        )
    db_session.rollback()

    # 2. Invalid HTTP status code fails CHECK
    scan, _ = _seed_scan()
    with pytest.raises(IntegrityError):
        record_raw_api_response(
            db_session, scan_run_id=scan.id, provider="pypi", success=False, status_code=999
        )
    db_session.rollback()

    # 3. completed_at before started_at fails CHECK
    now = datetime.now(UTC)
    early_scan, _ = _seed_scan()
    with pytest.raises(IntegrityError):
        complete_scan_run(
            db_session, early_scan, status="completed", completed_at=early_scan.started_at - timedelta(minutes=5)
        )
    db_session.rollback()

    # 4. Duplicate package_metadata per scan fails UNIQUE
    scan, _ = _seed_scan()
    store_package_metadata(db_session, scan_run_id=scan.id, latest_version="2.32.0")
    with pytest.raises(IntegrityError):
        store_package_metadata(db_session, scan_run_id=scan.id, latest_version="2.32.1")
    db_session.rollback()

    # 5. Duplicate repository_health per scan fails UNIQUE
    scan, _ = _seed_scan()
    store_repository_health(db_session, scan_run_id=scan.id, repository_url="https://github.com/psf/requests", stars=50000)
    with pytest.raises(IntegrityError):
        store_repository_health(db_session, scan_run_id=scan.id, repository_url="https://github.com/psf/requests", stars=50001)
    db_session.rollback()

    # 6. Duplicate advisory_id within same scan fails UNIQUE
    scan, _ = _seed_scan()
    store_vulnerability(db_session, scan_run_id=scan.id, advisory_id="GHSA-dup-1")
    with pytest.raises(IntegrityError):
        store_vulnerability(db_session, scan_run_id=scan.id, advisory_id="GHSA-dup-1")
    db_session.rollback()

    # 7. Negative stars fails CHECK
    scan, _ = _seed_scan()
    with pytest.raises(IntegrityError):
        store_repository_health(db_session, scan_run_id=scan.id, repository_url="https://github.com/psf/requests", stars=-1)
    db_session.rollback()


def test_historical_data_protection_restricts_deletes(db_session: Session) -> None:
    """Deleting parent rows must be blocked by ON DELETE RESTRICT when history exists."""
    org = create_organization(db_session, name="History Org", slug="history-org")
    team = create_team(db_session, organization_id=org.id, name="History Team", slug="history-team")
    dep = create_dependency(
        db_session,
        organization_id=org.id,
        team_id=team.id,
        package_name="flask",
        normalized_package_name="flask",
        installed_version="3.0.0",
        canonical_version="3",
    )
    scan = create_scan_run(db_session, dependency_id=dep.id, status="completed")
    record_raw_api_response(
        db_session, scan_run_id=scan.id, provider="pypi", success=True, status_code=200, response_json={"info": {"name": "Flask"}}
    )
    store_package_metadata(db_session, scan_run_id=scan.id, latest_version="3.1.0")
    store_vulnerability(db_session, scan_run_id=scan.id, advisory_id="GHSA-history")
    store_repository_health(db_session, scan_run_id=scan.id, repository_url="https://github.com/pallets/flask", stars=68000)

    for table_name, target_id in (
        ("scan_runs", scan.id),
        ("dependencies", dep.id),
        ("teams", team.id),
        ("organizations", org.id),
    ):
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                db_session.execute(
                    text(f"DELETE FROM {table_name} WHERE id = :id"),
                    {"id": target_id},
                )


def test_transaction_rollback_discards_uncommitted_data(migrated_engine: Engine) -> None:
    session_factory = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    with session_factory() as s:
        org = create_organization(s, name="Rollback Org", slug="rollback-org-test")
        team = create_team(s, organization_id=org.id, name="R Team", slug="r-team")
        create_dependency(
            s,
            organization_id=org.id,
            team_id=team.id,
            package_name="httpx",
            normalized_package_name="httpx",
            installed_version="0.28.0",
            canonical_version="0.28",
        )
        s.rollback()

    with session_factory() as s:
        assert s.scalar(select(Organization).where(Organization.slug == "rollback-org-test")) is None


def test_dependency_summary_sql_demonstration_queries(db_session: Session) -> None:
    """Verify database/queries/dependency_summary.sql semantics without double-counting."""
    org = create_organization(db_session, name="Local Workspace", slug="local-workspace")
    team = create_team(db_session, organization_id=org.id, name="Default", slug="default")

    # Dep 1: scanned, OSV succeeded with 2 vulnerabilities
    d_vuln = create_dependency(
        db_session, organization_id=org.id, team_id=team.id,
        package_name="Pillow", normalized_package_name="pillow", installed_version="9.0.0", canonical_version="9",
    )
    s_vuln = create_scan_run(db_session, dependency_id=d_vuln.id, status="completed")
    record_raw_api_response(db_session, scan_run_id=s_vuln.id, provider="osv", success=True, status_code=200, response_json={"vulns": []})
    store_package_metadata(db_session, scan_run_id=s_vuln.id, latest_version="11.0.0")
    store_repository_health(db_session, scan_run_id=s_vuln.id, repository_url="https://github.com/python-pillow/Pillow", stars=12000)
    store_vulnerability(db_session, scan_run_id=s_vuln.id, advisory_id="GHSA-1")
    store_vulnerability(db_session, scan_run_id=s_vuln.id, advisory_id="GHSA-2")

    # Dep 2: scanned, PyPI + OSV succeeded with 0 vulnerabilities (clean)
    d_clean = create_dependency(
        db_session, organization_id=org.id, team_id=team.id,
        package_name="httpx", normalized_package_name="httpx", installed_version="0.28.0", canonical_version="0.28",
    )
    s_clean = create_scan_run(db_session, dependency_id=d_clean.id, status="completed")
    record_raw_api_response(db_session, scan_run_id=s_clean.id, provider="pypi", success=True, status_code=200, response_json={"info": {"version": "0.28.0"}})
    record_raw_api_response(db_session, scan_run_id=s_clean.id, provider="osv", success=True, status_code=200, response_json={"vulns": []})

    # Dep 3: scanned, OSV FAILED -> must show NULL (NOT 0!)
    d_fail = create_dependency(
        db_session, organization_id=org.id, team_id=team.id,
        package_name="requests", normalized_package_name="requests", installed_version="2.31.0", canonical_version="2.31",
    )
    s_fail = create_scan_run(db_session, dependency_id=d_fail.id, status="partial")
    record_raw_api_response(db_session, scan_run_id=s_fail.id, provider="osv", success=False, status_code=503, error_message="timeout")

    # Dep 4: NEVER scanned -> must still appear with NULL scan/vuln count
    create_dependency(
        db_session, organization_id=org.id, team_id=team.id,
        package_name="click", normalized_package_name="click", installed_version="8.1.7", canonical_version="8.1.7",
    )

    # Split the two SQL statements from dependency_summary.sql and run both
    statements = [stmt.strip() for stmt in SUMMARY_SQL_PATH.read_text(encoding="utf-8").split(";") if stmt.strip()]
    assert len(statements) == 2

    rows = db_session.execute(text(statements[0])).mappings().all()
    by_pkg = {r["normalized_package_name"]: r for r in rows}
    assert set(by_pkg.keys()) == {"click", "httpx", "pillow", "requests"}
    assert by_pkg["click"]["latest_scan_id"] is None
    assert by_pkg["click"]["known_vulnerability_count"] is None
    assert by_pkg["httpx"]["known_vulnerability_count"] == 0
    assert by_pkg["pillow"]["known_vulnerability_count"] == 2
    assert by_pkg["requests"]["known_vulnerability_count"] is None

    summary = db_session.execute(text(statements[1])).mappings().one()
    assert dict(summary) == {
        "total_dependencies": 4,
        "never_scanned": 1,
        "with_known_vulnerabilities": 1,
        "osv_clean": 1,
        "security_unknown": 1,
    }
