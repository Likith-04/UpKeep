from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from packaging.version import InvalidVersion, Version

from app.core.config import settings

SecurityStatus = Literal["vulnerabilities_detected", "no_known_vulnerabilities", "unknown"]
FreshnessStatus = Literal["up_to_date", "update_available", "ahead_of_latest", "unknown"]
MaintenanceStatus = Literal["recently_active", "inactive", "archived", "unknown"]
OverallIndicator = Literal["needs_attention", "incomplete_assessment", "monitor", "healthy"]


@dataclass(frozen=True)
class HealthIndicators:
    """Explainable heuristic dependency health indicators (not an official rating)."""

    security: SecurityStatus
    version_freshness: FreshnessStatus
    repository_maintenance: MaintenanceStatus
    overall_indicator: OverallIndicator
    inactivity_threshold_days: int
    vulnerability_count: int | None


def evaluate_security(
    *,
    osv_succeeded: bool,
    vulnerability_count: int,
    pypi_succeeded: bool = True,
) -> tuple[SecurityStatus, int | None]:
    if not osv_succeeded:
        return "unknown", None
    if vulnerability_count > 0:
        return "vulnerabilities_detected", vulnerability_count
    # An empty OSV response cannot confirm safety when package existence was not established by PyPI.
    if not pypi_succeeded:
        return "unknown", None
    return "no_known_vulnerabilities", 0


def evaluate_version_freshness(
    *,
    installed_version: str,
    latest_version: str | None,
) -> FreshnessStatus:
    """Compare installed vs latest using PEP 440 semantics (never string ordering)."""
    if not latest_version:
        return "unknown"
    try:
        installed = Version(installed_version.strip())
        latest = Version(latest_version.strip())
    except InvalidVersion:
        return "unknown"

    if installed == latest:
        return "up_to_date"
    if installed < latest:
        return "update_available"
    return "ahead_of_latest"


def evaluate_repository_maintenance(
    *,
    github_available: bool,
    archived: bool | None,
    last_pushed_at: datetime | None,
    inactivity_threshold_days: int | None = None,
    now: datetime | None = None,
) -> MaintenanceStatus:
    if not github_available:
        return "unknown"
    if archived is True:
        return "archived"
    if last_pushed_at is None:
        return "unknown"

    reference_time = now if now is not None else datetime.now(UTC)
    pushed = last_pushed_at if last_pushed_at.tzinfo is not None else last_pushed_at.replace(tzinfo=UTC)
    threshold = (
        inactivity_threshold_days
        if inactivity_threshold_days is not None
        else settings.REPO_INACTIVITY_THRESHOLD_DAYS
    )
    age_days = (reference_time - pushed.astimezone(UTC)).days
    if age_days > threshold:
        return "inactive"
    return "recently_active"


def evaluate_dependency_health(
    *,
    installed_version: str,
    osv_succeeded: bool,
    vulnerability_count: int,
    latest_version: str | None,
    github_available: bool,
    archived: bool | None,
    last_pushed_at: datetime | None,
    pypi_succeeded: bool = True,
    inactivity_threshold_days: int | None = None,
    now: datetime | None = None,
) -> HealthIndicators:
    """Compute explainable dimension-level indicators plus a heuristic summary."""
    threshold = (
        inactivity_threshold_days
        if inactivity_threshold_days is not None
        else settings.REPO_INACTIVITY_THRESHOLD_DAYS
    )

    security, safe_vuln_count = evaluate_security(
        osv_succeeded=osv_succeeded,
        vulnerability_count=vulnerability_count,
        pypi_succeeded=pypi_succeeded,
    )
    freshness = evaluate_version_freshness(
        installed_version=installed_version,
        latest_version=latest_version,
    )
    maintenance = evaluate_repository_maintenance(
        github_available=github_available,
        archived=archived,
        last_pushed_at=last_pushed_at,
        inactivity_threshold_days=threshold,
        now=now,
    )

    if security == "vulnerabilities_detected":
        overall: OverallIndicator = "needs_attention"
    elif "unknown" in (security, freshness, maintenance):
        overall = "incomplete_assessment"
    elif maintenance in ("archived", "inactive") or freshness == "update_available":
        overall = "monitor"
    else:
        overall = "healthy"

    return HealthIndicators(
        security=security,
        version_freshness=freshness,
        repository_maintenance=maintenance,
        overall_indicator=overall,
        inactivity_threshold_days=threshold,
        vulnerability_count=safe_vuln_count,
    )
