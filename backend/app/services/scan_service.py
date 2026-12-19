import logging
import uuid
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from typing import Literal

import httpx
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import log_event
from app.database.session import get_session_factory
from app.models import Dependency, PackageMetadata, RawApiResponse, RepositoryHealth, ScanRun, Vulnerability
from app.repositories import (
    complete_scan_run,
    count_scan_runs,
    create_scan_run,
    get_latest_scan_run,
    get_scan_details,
    get_scan_run_for_dependency,
    list_scan_runs,
    record_raw_api_response,
    store_package_metadata,
    store_repository_health,
    store_vulnerability,
)
from app.schemas.scan import (
    HealthIndicatorsResponse,
    PackageMetadataResponse,
    ProviderStatusResponse,
    RepositoryHealthResponse,
    ScanDetailResponse,
    ScanSummaryResponse,
    VulnerabilityResponse,
)
from app.services.health_evaluator import evaluate_dependency_health
from app.services.providers import (
    ProviderFetchResult,
    build_http_client,
    fetch_github_repository,
    fetch_osv_vulnerabilities,
    fetch_pypi_package,
)
from app.services.providers.base import sanitize_error_message

logger = logging.getLogger(__name__)

ScanFinalStatus = Literal["completed", "partial", "failed"]


class ScanAlreadyInProgressError(Exception):
    """Raised when an active pending/running scan already exists for a dependency."""


class ScanNotFoundError(Exception):
    """Raised when a scan does not exist for the requested dependency."""


def determine_scan_status(
    *,
    pypi_result: ProviderFetchResult,
    osv_result: ProviderFetchResult,
    github_result: ProviderFetchResult,
) -> tuple[ScanFinalStatus, str | None]:
    """Compute final scan status and sanitized error summary from provider outcomes.

    Rules:
    - completed: PyPI OK AND OSV OK AND (GitHub OK OR GitHub not_applicable).
    - failed:    Neither PyPI nor OSV nor GitHub succeeded.
    - partial:   At least one provider succeeded, but at least one applicable provider failed.
    """
    errors: list[str] = []
    for res in (pypi_result, osv_result, github_result):
        if not res.success and res.status != "not_applicable":
            errors.append(f"{res.provider}: {res.error_message or res.status}")

    github_ok_or_na = github_result.success or github_result.status == "not_applicable"
    if pypi_result.success and osv_result.success and github_ok_or_na:
        return "completed", None

    if not pypi_result.success and not osv_result.success and not github_result.success:
        return "failed", sanitize_error_message("; ".join(errors) or "All providers failed.")

    return "partial", sanitize_error_message("; ".join(errors) or "One or more providers failed.")


def _classify_persisted_provider_status(row: RawApiResponse) -> str:
    if row.success:
        return "success"
    if row.status_code == 429:
        return "rate_limited"
    if row.provider == "github" and row.status_code == 403 and "rate limit" in (row.error_message or "").lower():
        return "rate_limited"
    if row.status_code == 404:
        return "not_found"
    return "failed"


def _build_provider_status_map(
    raw_rows: list[RawApiResponse],
    scan_status: str,
) -> list[ProviderStatusResponse]:
    """Build sanitized provider status entries without exposing raw JSON payloads."""
    by_provider: dict[str, RawApiResponse] = {row.provider: row for row in raw_rows}
    statuses: list[ProviderStatusResponse] = []

    for provider in ("pypi", "osv", "github"):
        row = by_provider.get(provider)
        if row is not None:
            statuses.append(
                ProviderStatusResponse(
                    provider=provider,
                    status=_classify_persisted_provider_status(row),  # type: ignore[arg-type]
                    http_status_code=row.status_code,
                    error_message=row.error_message,
                    fetched_at=row.fetched_at,
                )
            )
        elif provider == "github" and scan_status in ("completed", "partial"):
            statuses.append(
                ProviderStatusResponse(
                    provider="github",
                    status="not_applicable",
                    http_status_code=None,
                    error_message="No valid GitHub repository URL available.",
                    fetched_at=None,
                )
            )
        else:
            statuses.append(
                ProviderStatusResponse(
                    provider=provider,
                    status="unavailable",
                    http_status_code=None,
                    error_message=None,
                    fetched_at=None,
                )
            )

    return statuses


def _build_scan_detail_response(
    *,
    dependency: Dependency,
    scan_run: ScanRun,
    raw_rows: list[RawApiResponse],
    metadata: PackageMetadata | None,
    vulnerabilities: list[Vulnerability],
    repo_health: RepositoryHealth | None,
) -> ScanDetailResponse:
    osv_row = next((r for r in raw_rows if r.provider == "osv"), None)
    osv_succeeded = bool(osv_row and osv_row.success)
    pypi_row = next((r for r in raw_rows if r.provider == "pypi"), None)
    pypi_succeeded = bool(pypi_row and pypi_row.success)

    indicators = evaluate_dependency_health(
        installed_version=dependency.installed_version,
        osv_succeeded=osv_succeeded,
        vulnerability_count=len(vulnerabilities),
        latest_version=metadata.latest_version if metadata else None,
        github_available=repo_health is not None,
        archived=repo_health.archived if repo_health else None,
        last_pushed_at=repo_health.last_pushed_at if repo_health else None,
        pypi_succeeded=pypi_succeeded,
    )

    return ScanDetailResponse(
        id=scan_run.id,
        dependency_id=scan_run.dependency_id,
        status=scan_run.status,
        started_at=scan_run.started_at,
        completed_at=scan_run.completed_at,
        error_summary=scan_run.error_summary,
        package_name=dependency.package_name,
        normalized_package_name=dependency.normalized_package_name,
        installed_version=dependency.installed_version,
        canonical_version=dependency.canonical_version,
        provider_statuses=_build_provider_status_map(raw_rows, scan_run.status),
        metadata=PackageMetadataResponse.model_validate(metadata) if metadata else None,
        vulnerabilities=[VulnerabilityResponse.model_validate(v) for v in vulnerabilities],
        repository_health=(
            RepositoryHealthResponse.model_validate(repo_health) if repo_health else None
        ),
        health_indicators=HealthIndicatorsResponse(
            security=indicators.security,
            version_freshness=indicators.version_freshness,
            repository_maintenance=indicators.repository_maintenance,
            overall_indicator=indicators.overall_indicator,
            inactivity_threshold_days=indicators.inactivity_threshold_days,
            vulnerability_count=indicators.vulnerability_count,
        ),
    )


def recover_stale_scans(
    *,
    session_factory: Callable[[], Session] | None = None,
    stale_after_minutes: int | None = None,
) -> int:
    """Atomically finalize orphaned pending/running scans older than the timeout.

    Only rows still in ('pending', 'running') AND started before cutoff are updated,
    so healthy active scans and already-finalized scans are never touched.
    """
    make_session = session_factory if session_factory is not None else get_session_factory()
    timeout_minutes = (
        stale_after_minutes
        if stale_after_minutes is not None
        else settings.SCAN_STALE_TIMEOUT_MINUTES
    )
    now = datetime.now(UTC)
    cutoff = now - timedelta(minutes=timeout_minutes)

    with make_session() as session:
        stmt = (
            update(ScanRun)
            .where(
                ScanRun.status.in_(("pending", "running")),
                ScanRun.started_at < cutoff,
            )
            .values(
                status="failed",
                completed_at=now,
                error_summary=(
                    f"Scan exceeded stale timeout ({timeout_minutes} minutes) "
                    "and was recovered as failed."
                ),
            )
        )
        result = session.execute(stmt)
        recovered = int(result.rowcount or 0)
        session.commit()

    if recovered > 0:
        log_event(
            logger,
            logging.WARNING,
            "scan.stale_recovered",
            "Recovered stale scan runs",
            recovered_count=recovered,
            timeout_minutes=timeout_minutes,
        )
    return recovered


def execute_dependency_scan(
    *,
    dependency: Dependency,
    session_factory: Callable[[], Session] | None = None,
    http_client: httpx.Client | None = None,
    github_token: str | None = None,
) -> ScanDetailResponse:
    """Execute a 3-provider scan using short DB transactions separated from HTTP I/O.

    Transaction boundaries:
      TX 1: Insert scan_run (status='running'); partial unique index blocks overlaps.
      HTTP: Call PyPI, OSV.dev, and GitHub (no open DB transaction!).
      TX 2: Persist raw_api_responses, normalized tables, and finalized scan_run status.
      Fallback TX: On unexpected error, mark scan_run 'failed' so it never hangs 'running'.
    """
    make_session = session_factory if session_factory is not None else get_session_factory()
    token = github_token if github_token is not None else settings.GITHUB_TOKEN

    # TX 1: claim active scan slot atomically in PostgreSQL.
    with make_session() as s1:
        try:
            scan_run = create_scan_run(s1, dependency_id=dependency.id, status="running")
            s1.commit()
            scan_id = scan_run.id
        except IntegrityError as exc:
            s1.rollback()
            raise ScanAlreadyInProgressError(
                "A scan is already in progress for this dependency."
            ) from exc

    # HTTP phase (zero DB transaction held open).
    try:
        client_cm = nullcontext(http_client) if http_client is not None else build_http_client()
        with client_cm as client:
            pypi_result, pypi_meta = fetch_pypi_package(client, dependency.normalized_package_name)
            osv_result, osv_vulns = fetch_osv_vulnerabilities(
                client,
                dependency.normalized_package_name,
                dependency.installed_version,
            )

            if pypi_result.success and pypi_meta is not None:
                github_result, github_health = fetch_github_repository(
                    client,
                    pypi_meta.source_repository_url,
                    github_token=token,
                )
            else:
                github_result = ProviderFetchResult(
                    provider="github",
                    success=False,
                    status="not_applicable",
                    error_message="PyPI metadata unavailable; GitHub repository could not be resolved.",
                )
                github_health = None

        final_status, error_summary = determine_scan_status(
            pypi_result=pypi_result,
            osv_result=osv_result,
            github_result=github_result,
        )

        # TX 2: persist raw payloads, normalized records, and finalized scan status.
        with make_session() as s2:
            # Record every attempted HTTP provider call (skip synthetic not_applicable rows).
            for res in (pypi_result, osv_result, github_result):
                if res.status == "not_applicable":
                    continue
                record_raw_api_response(
                    s2,
                    scan_run_id=scan_id,
                    provider=res.provider,
                    success=res.success,
                    response_json=res.raw_json if res.success else None,
                    status_code=res.http_status_code,
                    error_message=res.error_message,
                )

            if pypi_result.success and pypi_meta is not None:
                store_package_metadata(
                    s2,
                    scan_run_id=scan_id,
                    latest_version=pypi_meta.latest_version,
                    description=pypi_meta.description,
                    source_repository_url=pypi_meta.source_repository_url,
                    latest_release_date=pypi_meta.latest_release_date,
                )

            if osv_result.success and osv_vulns is not None:
                for vuln in osv_vulns:
                    store_vulnerability(
                        s2,
                        scan_run_id=scan_id,
                        advisory_id=vuln.advisory_id,
                        summary=vuln.summary,
                        severity=vuln.severity,
                        affected_ranges=vuln.affected_ranges,
                        references=vuln.references,
                    )

            if github_result.success and github_health is not None:
                store_repository_health(
                    s2,
                    scan_run_id=scan_id,
                    repository_url=github_health.repository_url,
                    stars=github_health.stars,
                    forks=github_health.forks,
                    open_issues=github_health.open_issues,
                    last_pushed_at=github_health.last_pushed_at,
                    archived=github_health.archived,
                )

            persisted_scan = s2.get(ScanRun, scan_id)
            assert persisted_scan is not None
            complete_scan_run(
                s2,
                persisted_scan,
                status=final_status,
                error_summary=error_summary,
            )
            s2.commit()
            log_event(
                logger,
                logging.INFO,
                "scan.completed",
                "Dependency scan finalized",
                scan_id=str(scan_id),
                dependency_id=str(dependency.id),
                package=dependency.normalized_package_name,
                status=final_status,
                pypi_status=pypi_result.status,
                osv_status=osv_result.status,
                github_status=github_result.status,
            )

            raw_rows, metadata, vulns, repo_health = get_scan_details(s2, scan_run_id=scan_id)
            return _build_scan_detail_response(
                dependency=dependency,
                scan_run=persisted_scan,
                raw_rows=raw_rows,
                metadata=metadata,
                vulnerabilities=vulns,
                repo_health=repo_health,
            )

    except Exception as exc:
        logger.exception("Unexpected error during scan %s: %s", scan_id, type(exc).__name__)
        try:
            with make_session() as s_err:
                stuck = s_err.get(ScanRun, scan_id)
                if stuck is not None and stuck.status in ("pending", "running"):
                    complete_scan_run(
                        s_err,
                        stuck,
                        status="failed",
                        error_summary="Unexpected internal error during scan execution.",
                    )
                    s_err.commit()
        except Exception:
            logger.exception("Failed to mark scan %s as failed after unexpected error.", scan_id)
        raise


def list_dependency_scans(
    session: Session,
    *,
    dependency_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ScanSummaryResponse], int]:
    total = count_scan_runs(session, dependency_id=dependency_id)
    scans = list_scan_runs(session, dependency_id=dependency_id, limit=limit, offset=offset)
    return [ScanSummaryResponse.model_validate(s) for s in scans], total


def get_dependency_scan_detail(
    session: Session,
    *,
    dependency: Dependency,
    scan_id: uuid.UUID,
) -> ScanDetailResponse:
    scan_run = get_scan_run_for_dependency(session, dependency_id=dependency.id, scan_id=scan_id)
    if scan_run is None:
        raise ScanNotFoundError("Scan not found.")
    raw_rows, metadata, vulns, repo_health = get_scan_details(session, scan_run_id=scan_run.id)
    return _build_scan_detail_response(
        dependency=dependency,
        scan_run=scan_run,
        raw_rows=raw_rows,
        metadata=metadata,
        vulnerabilities=vulns,
        repo_health=repo_health,
    )


def get_latest_dependency_scan_detail(
    session: Session,
    *,
    dependency: Dependency,
) -> ScanDetailResponse:
    scan_run = get_latest_scan_run(session, dependency_id=dependency.id)
    if scan_run is None:
        raise ScanNotFoundError("No scans found for this dependency.")
    raw_rows, metadata, vulns, repo_health = get_scan_details(session, scan_run_id=scan_run.id)
    return _build_scan_detail_response(
        dependency=dependency,
        scan_run=scan_run,
        raw_rows=raw_rows,
        metadata=metadata,
        vulnerabilities=vulns,
        repo_health=repo_health,
    )
