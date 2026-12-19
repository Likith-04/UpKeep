import uuid
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Dependency, Organization, RawApiResponse, ScanRun, Team, Vulnerability
from app.schemas.dependency import DependencyLatestScanSummary, DependencyResponse
from app.schemas.scan import ProviderStatusResponse
from app.schemas.workspace import (
    WorkspaceActivityItem,
    WorkspaceSecurityFinding,
    WorkspaceSummaryResponse,
)
from app.services.health_evaluator import evaluate_dependency_health
from app.services.scan_service import _build_provider_status_map


def _duration_ms(started_at: datetime, completed_at: datetime | None) -> int | None:
    if completed_at is None:
        return None
    delta = (completed_at - started_at).total_seconds() * 1000
    return max(0, int(round(delta)))


def _fetch_enriched_dependencies_rows(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
) -> list[tuple[Dependency, DependencyLatestScanSummary | None]]:
    """Load all dependencies for a workspace + their latest scan state in a single SQL query."""
    sql = text(
        """
        WITH vuln_counts AS (
            SELECT scan_run_id, COUNT(id)::INTEGER AS vuln_count
            FROM vulnerabilities
            GROUP BY scan_run_id
        )
        SELECT
            d.id,
            ls.id                AS scan_id,
            ls.status            AS scan_status,
            ls.started_at        AS scan_started_at,
            ls.completed_at      AS scan_completed_at,
            pm.latest_version    AS latest_version,
            rh.stars             AS stars,
            rh.last_pushed_at    AS last_pushed_at,
            rh.archived          AS archived,
            (rh.id IS NOT NULL)  AS github_available,
            pypi_raw.success     AS pypi_succeeded,
            osv_raw.success      AS osv_succeeded,
            COALESCE(vc.vuln_count, 0) AS vuln_count
        FROM dependencies AS d
        LEFT JOIN LATERAL (
            SELECT sr.id, sr.status, sr.started_at, sr.completed_at
            FROM scan_runs AS sr
            WHERE sr.dependency_id = d.id
            ORDER BY sr.started_at DESC, sr.id DESC
            LIMIT 1
        ) AS ls ON TRUE
        LEFT JOIN package_metadata AS pm ON pm.scan_run_id = ls.id
        LEFT JOIN repository_health AS rh ON rh.scan_run_id = ls.id
        LEFT JOIN raw_api_responses AS pypi_raw
            ON pypi_raw.scan_run_id = ls.id AND pypi_raw.provider = 'pypi'
        LEFT JOIN raw_api_responses AS osv_raw
            ON osv_raw.scan_run_id = ls.id AND osv_raw.provider = 'osv'
        LEFT JOIN vuln_counts AS vc ON vc.scan_run_id = ls.id
        WHERE d.organization_id = :org_id
          AND d.team_id = :team_id
        ORDER BY d.normalized_package_name ASC, d.canonical_version ASC, d.id ASC
        """
    )

    deps = list(
        session.scalars(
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
        ).all()
    )
    if not deps:
        return []

    rows = session.execute(sql, {"org_id": organization_id, "team_id": team_id}).mappings().all()
    row_by_dep_id = {r["id"]: r for r in rows}

    enriched: list[tuple[Dependency, DependencyLatestScanSummary | None]] = []
    for dep in deps:
        r = row_by_dep_id.get(dep.id)
        if r is None or r["scan_id"] is None:
            enriched.append((dep, None))
            continue

        indicators = evaluate_dependency_health(
            installed_version=dep.installed_version,
            osv_succeeded=bool(r["osv_succeeded"]),
            vulnerability_count=int(r["vuln_count"]),
            latest_version=r["latest_version"],
            github_available=bool(r["github_available"]),
            archived=r["archived"],
            last_pushed_at=r["last_pushed_at"],
            pypi_succeeded=bool(r["pypi_succeeded"]),
        )
        summary = DependencyLatestScanSummary(
            scan_id=r["scan_id"],
            status=r["scan_status"],
            started_at=r["scan_started_at"],
            completed_at=r["scan_completed_at"],
            latest_version=r["latest_version"],
            security=indicators.security,
            version_freshness=indicators.version_freshness,
            repository_maintenance=indicators.repository_maintenance,
            overall_indicator=indicators.overall_indicator,
            vulnerability_count=indicators.vulnerability_count,
            stars=r["stars"],
            archived=r["archived"],
        )
        enriched.append((dep, summary))

    return enriched


def list_enriched_workspace_dependencies(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
    search: str | None = None,
    status_filter: str | None = None,
) -> tuple[list[DependencyResponse], int]:
    enriched = _fetch_enriched_dependencies_rows(
        session,
        organization_id=organization_id,
        team_id=team_id,
    )

    if search and search.strip():
        needle = search.strip().lower()
        enriched = [
            (dep, summary)
            for dep, summary in enriched
            if needle in dep.package_name.lower() or needle in dep.normalized_package_name.lower()
        ]

    if status_filter and status_filter != "all":
        if status_filter == "never_scanned":
            enriched = [(d, s) for d, s in enriched if s is None]
        elif status_filter == "vulnerable":
            enriched = [(d, s) for d, s in enriched if s is not None and s.security == "vulnerabilities_detected"]
        elif status_filter == "update_available":
            enriched = [(d, s) for d, s in enriched if s is not None and s.version_freshness == "update_available"]
        elif status_filter == "incomplete":
            enriched = [(d, s) for d, s in enriched if s is not None and s.overall_indicator == "incomplete_assessment"]
        elif status_filter == "monitor":
            enriched = [(d, s) for d, s in enriched if s is not None and s.overall_indicator == "monitor"]
        elif status_filter == "healthy":
            enriched = [(d, s) for d, s in enriched if s is not None and s.overall_indicator == "healthy"]

    total = len(enriched)
    page = enriched[offset : offset + limit]

    items: list[DependencyResponse] = []
    for dep, summary in page:
        resp = DependencyResponse.model_validate(dep)
        resp.latest_scan = summary
        items.append(resp)

    return items, total


def list_workspace_activity(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
    status_filter: str | None = None,
) -> tuple[list[WorkspaceActivityItem], int]:
    base_stmt = (
        select(ScanRun, Dependency)
        .join(Dependency, Dependency.id == ScanRun.dependency_id)
        .where(
            Dependency.organization_id == organization_id,
            Dependency.team_id == team_id,
        )
    )
    count_stmt = (
        select(func.count(ScanRun.id))
        .join(Dependency, Dependency.id == ScanRun.dependency_id)
        .where(
            Dependency.organization_id == organization_id,
            Dependency.team_id == team_id,
        )
    )

    if status_filter and status_filter != "all":
        base_stmt = base_stmt.where(ScanRun.status == status_filter)
        count_stmt = count_stmt.where(ScanRun.status == status_filter)

    total = int(session.scalar(count_stmt) or 0)
    rows = session.execute(
        base_stmt.order_by(ScanRun.started_at.desc(), ScanRun.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    if not rows:
        return [], total

    # Batch-load raw_api_responses for all scans on this page (zero N+1!).
    scan_ids = [sr.id for sr, _ in rows]
    raw_rows = list(
        session.scalars(
            select(RawApiResponse).where(RawApiResponse.scan_run_id.in_(scan_ids))
        ).all()
    )
    raw_by_scan: dict[uuid.UUID, list[RawApiResponse]] = {}
    for raw in raw_rows:
        raw_by_scan.setdefault(raw.scan_run_id, []).append(raw)

    items: list[WorkspaceActivityItem] = []
    for sr, dep in rows:
        provider_statuses: list[ProviderStatusResponse] = _build_provider_status_map(
            raw_by_scan.get(sr.id, []),
            sr.status,
        )
        items.append(
            WorkspaceActivityItem(
                scan_id=sr.id,
                dependency_id=dep.id,
                package_name=dep.package_name,
                normalized_package_name=dep.normalized_package_name,
                installed_version=dep.installed_version,
                status=sr.status,
                started_at=sr.started_at,
                completed_at=sr.completed_at,
                duration_ms=_duration_ms(sr.started_at, sr.completed_at),
                error_summary=sr.error_summary,
                provider_statuses=provider_statuses,
            )
        )

    return items, total


def list_workspace_security_findings(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    limit: int = 25,
    offset: int = 0,
    severity: str | None = None,
) -> tuple[list[WorkspaceSecurityFinding], int]:
    """List vulnerabilities strictly from each dependency's latest scan."""
    latest_scan_sql = text(
        """
        SELECT ls.id AS scan_id
        FROM dependencies AS d
        INNER JOIN LATERAL (
            SELECT sr.id
            FROM scan_runs AS sr
            WHERE sr.dependency_id = d.id
            ORDER BY sr.started_at DESC, sr.id DESC
            LIMIT 1
        ) AS ls ON TRUE
        WHERE d.organization_id = :org_id
          AND d.team_id = :team_id
        """
    )
    latest_scan_ids = [
        r[0]
        for r in session.execute(
            latest_scan_sql,
            {"org_id": organization_id, "team_id": team_id},
        ).all()
    ]
    if not latest_scan_ids:
        return [], 0

    base_stmt = (
        select(Vulnerability, ScanRun, Dependency)
        .join(ScanRun, ScanRun.id == Vulnerability.scan_run_id)
        .join(Dependency, Dependency.id == ScanRun.dependency_id)
        .where(Vulnerability.scan_run_id.in_(latest_scan_ids))
    )
    count_stmt = (
        select(func.count(Vulnerability.id))
        .where(Vulnerability.scan_run_id.in_(latest_scan_ids))
    )

    if severity and severity != "ALL":
        norm_sev = severity.strip().upper()
        if norm_sev == "UNKNOWN":
            base_stmt = base_stmt.where(Vulnerability.severity.is_(None))
            count_stmt = count_stmt.where(Vulnerability.severity.is_(None))
        else:
            base_stmt = base_stmt.where(Vulnerability.severity == norm_sev)
            count_stmt = count_stmt.where(Vulnerability.severity == norm_sev)

    total = int(session.scalar(count_stmt) or 0)
    rows = session.execute(
        base_stmt.order_by(
            Vulnerability.fetched_at.desc(),
            Dependency.normalized_package_name.asc(),
            Vulnerability.advisory_id.asc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        WorkspaceSecurityFinding(
            id=vuln.id,
            scan_id=sr.id,
            dependency_id=dep.id,
            package_name=dep.package_name,
            normalized_package_name=dep.normalized_package_name,
            installed_version=dep.installed_version,
            advisory_id=vuln.advisory_id,
            severity=vuln.severity,
            summary=vuln.summary,
            affected_ranges=vuln.affected_ranges,
            references=vuln.references,
            scanned_at=sr.completed_at or sr.started_at,
            is_latest_scan=True,
        )
        for vuln, sr, dep in rows
    ]
    return items, total


def get_workspace_summary(
    session: Session,
    *,
    org: Organization,
    team: Team,
) -> WorkspaceSummaryResponse:
    enriched = _fetch_enriched_dependencies_rows(
        session,
        organization_id=org.id,
        team_id=team.id,
    )
    recent_scans, _ = list_workspace_activity(
        session,
        organization_id=org.id,
        team_id=team.id,
        limit=5,
        offset=0,
    )

    never_scanned = sum(1 for _, s in enriched if s is None)
    with_known_vulns = sum(1 for _, s in enriched if s is not None and s.security == "vulnerabilities_detected")
    requiring_attention = sum(1 for _, s in enriched if s is not None and s.overall_indicator == "needs_attention")
    updates_available = sum(1 for _, s in enriched if s is not None and s.version_freshness == "update_available")
    incomplete = sum(1 for _, s in enriched if s is not None and s.overall_indicator == "incomplete_assessment")
    healthy = sum(1 for _, s in enriched if s is not None and s.overall_indicator == "healthy")
    osv_clean_verified = sum(1 for _, s in enriched if s is not None and s.security == "no_known_vulnerabilities")

    return WorkspaceSummaryResponse(
        organization_name=org.name,
        organization_slug=org.slug,
        team_name=team.name,
        team_slug=team.slug,
        app_version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        total_dependencies=len(enriched),
        requiring_attention=requiring_attention,
        with_known_vulnerabilities=with_known_vulns,
        updates_available=updates_available,
        incomplete_assessments=incomplete,
        never_scanned=never_scanned,
        healthy_dependencies=healthy,
        osv_clean_verified=osv_clean_verified,
        recent_scans=recent_scans,
    )
