import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Dependency,
    Organization,
    PackageMetadata,
    RawApiResponse,
    RepositoryHealth,
    ScanRun,
    Team,
    Vulnerability,
)


def create_organization(session: Session, *, name: str, slug: str) -> Organization:
    org = Organization(name=name.strip(), slug=slug.strip().lower())
    session.add(org)
    session.flush()
    return org


def get_organization_by_slug(session: Session, *, slug: str) -> Organization | None:
    stmt = select(Organization).where(Organization.slug == slug.strip().lower())
    return session.scalar(stmt)


def create_team(
    session: Session,
    *,
    organization_id: uuid.UUID,
    name: str,
    slug: str,
) -> Team:
    team = Team(
        organization_id=organization_id,
        name=name.strip(),
        slug=slug.strip().lower(),
    )
    session.add(team)
    session.flush()
    return team


def get_team_by_slug(
    session: Session,
    *,
    organization_id: uuid.UUID,
    slug: str,
) -> Team | None:
    stmt = select(Team).where(
        Team.organization_id == organization_id,
        Team.slug == slug.strip().lower(),
    )
    return session.scalar(stmt)


def create_dependency(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    package_name: str,
    normalized_package_name: str,
    installed_version: str,
    canonical_version: str,
    ecosystem: str = "PyPI",
) -> Dependency:
    dependency = Dependency(
        organization_id=organization_id,
        team_id=team_id,
        package_name=package_name,
        normalized_package_name=normalized_package_name,
        ecosystem=ecosystem,
        installed_version=installed_version,
        canonical_version=canonical_version,
    )
    session.add(dependency)
    session.flush()
    return dependency


def get_dependency_for_team(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    dependency_id: uuid.UUID,
) -> Dependency | None:
    """Fetch a dependency strictly within the owning organization and team."""
    stmt = select(Dependency).where(
        Dependency.id == dependency_id,
        Dependency.organization_id == organization_id,
        Dependency.team_id == team_id,
    )
    return session.scalar(stmt)


def count_dependencies_for_team(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
) -> int:
    stmt = select(func.count(Dependency.id)).where(
        Dependency.organization_id == organization_id,
        Dependency.team_id == team_id,
    )
    return int(session.scalar(stmt) or 0)


def list_dependencies_for_team(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[Dependency]:
    """List dependencies strictly scoped to one org/team with deterministic ordering."""
    stmt = (
        select(Dependency)
        .where(
            Dependency.organization_id == organization_id,
            Dependency.team_id == team_id,
        )
        .order_by(
            Dependency.normalized_package_name.asc(),
            Dependency.canonical_version.asc(),
            Dependency.id.asc(),
        )
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(stmt).all())


def create_scan_run(
    session: Session,
    *,
    dependency_id: uuid.UUID,
    status: str = "pending",
    started_at: datetime | None = None,
) -> ScanRun:
    scan_run = ScanRun(
        dependency_id=dependency_id,
        status=status,
        started_at=started_at if started_at is not None else datetime.now(UTC),
    )
    session.add(scan_run)
    session.flush()
    return scan_run


def complete_scan_run(
    session: Session,
    scan_run: ScanRun,
    *,
    status: str,
    error_summary: str | None = None,
    completed_at: datetime | None = None,
) -> ScanRun:
    scan_run.status = status
    scan_run.completed_at = completed_at if completed_at is not None else datetime.now(UTC)
    scan_run.error_summary = error_summary
    session.flush()
    return scan_run


def count_scan_runs(session: Session, *, dependency_id: uuid.UUID) -> int:
    stmt = select(func.count(ScanRun.id)).where(ScanRun.dependency_id == dependency_id)
    return int(session.scalar(stmt) or 0)


def list_scan_runs(
    session: Session,
    *,
    dependency_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[ScanRun]:
    stmt = (
        select(ScanRun)
        .where(ScanRun.dependency_id == dependency_id)
        .order_by(ScanRun.started_at.desc(), ScanRun.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(stmt).all())


def get_scan_run_for_dependency(
    session: Session,
    *,
    dependency_id: uuid.UUID,
    scan_id: uuid.UUID,
) -> ScanRun | None:
    stmt = select(ScanRun).where(
        ScanRun.id == scan_id,
        ScanRun.dependency_id == dependency_id,
    )
    return session.scalar(stmt)


def get_latest_scan_run(
    session: Session,
    *,
    dependency_id: uuid.UUID,
) -> ScanRun | None:
    stmt = (
        select(ScanRun)
        .where(ScanRun.dependency_id == dependency_id)
        .order_by(ScanRun.started_at.desc(), ScanRun.id.desc())
        .limit(1)
    )
    return session.scalar(stmt)


def get_scan_details(
    session: Session,
    *,
    scan_run_id: uuid.UUID,
) -> tuple[
    list[RawApiResponse],
    PackageMetadata | None,
    list[Vulnerability],
    RepositoryHealth | None,
]:
    raw_rows = list(
        session.scalars(
            select(RawApiResponse)
            .where(RawApiResponse.scan_run_id == scan_run_id)
            .order_by(RawApiResponse.provider.asc(), RawApiResponse.fetched_at.asc())
        ).all()
    )
    metadata = session.scalar(
        select(PackageMetadata).where(PackageMetadata.scan_run_id == scan_run_id)
    )
    vulnerabilities = list(
        session.scalars(
            select(Vulnerability)
            .where(Vulnerability.scan_run_id == scan_run_id)
            .order_by(Vulnerability.advisory_id.asc())
        ).all()
    )
    repo_health = session.scalar(
        select(RepositoryHealth).where(RepositoryHealth.scan_run_id == scan_run_id)
    )
    return raw_rows, metadata, vulnerabilities, repo_health


def record_raw_api_response(
    session: Session,
    *,
    scan_run_id: uuid.UUID,
    provider: str,
    success: bool,
    response_json: dict[str, Any] | list[Any] | None = None,
    status_code: int | None = None,
    error_message: str | None = None,
) -> RawApiResponse:
    record = RawApiResponse(
        scan_run_id=scan_run_id,
        provider=provider,
        response_json=response_json,
        status_code=status_code,
        success=success,
        error_message=error_message,
        fetched_at=datetime.now(UTC),
    )
    session.add(record)
    session.flush()
    return record


def store_package_metadata(
    session: Session,
    *,
    scan_run_id: uuid.UUID,
    latest_version: str | None = None,
    description: str | None = None,
    source_repository_url: str | None = None,
    latest_release_date: datetime | None = None,
) -> PackageMetadata:
    record = PackageMetadata(
        scan_run_id=scan_run_id,
        latest_version=latest_version,
        description=description,
        source_repository_url=source_repository_url,
        latest_release_date=latest_release_date,
        fetched_at=datetime.now(UTC),
    )
    session.add(record)
    session.flush()
    return record


def store_vulnerability(
    session: Session,
    *,
    scan_run_id: uuid.UUID,
    advisory_id: str,
    summary: str | None = None,
    severity: str | None = None,
    affected_ranges: list[dict[str, Any]] | None = None,
    references: list[dict[str, Any]] | None = None,
) -> Vulnerability:
    record = Vulnerability(
        scan_run_id=scan_run_id,
        advisory_id=advisory_id,
        summary=summary,
        severity=severity,
        affected_ranges=affected_ranges if affected_ranges is not None else [],
        references=references if references is not None else [],
        fetched_at=datetime.now(UTC),
    )
    session.add(record)
    session.flush()
    return record


def store_repository_health(
    session: Session,
    *,
    scan_run_id: uuid.UUID,
    repository_url: str,
    stars: int | None = None,
    forks: int | None = None,
    open_issues: int | None = None,
    last_pushed_at: datetime | None = None,
    archived: bool | None = None,
) -> RepositoryHealth:
    record = RepositoryHealth(
        scan_run_id=scan_run_id,
        repository_url=repository_url,
        stars=stars,
        forks=forks,
        open_issues=open_issues,
        last_pushed_at=last_pushed_at,
        archived=archived,
        fetched_at=datetime.now(UTC),
    )
    session.add(record)
    session.flush()
    return record
