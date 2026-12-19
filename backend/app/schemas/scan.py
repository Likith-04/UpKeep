import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ProviderStatusResponse(BaseModel):
    """Sanitized status for a single provider within a scan (no raw payload exposed)."""

    provider: Literal["pypi", "osv", "github"]
    status: Literal[
        "success",
        "failed",
        "rate_limited",
        "not_found",
        "not_applicable",
        "unavailable",
    ]
    http_status_code: int | None = None
    error_message: str | None = None
    fetched_at: datetime | None = None


class PackageMetadataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    latest_version: str | None = None
    description: str | None = None
    source_repository_url: str | None = None
    latest_release_date: datetime | None = None
    fetched_at: datetime


class VulnerabilityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    advisory_id: str
    summary: str | None = None
    severity: str | None = None
    affected_ranges: list[dict[str, Any]]
    references: list[dict[str, Any]]
    fetched_at: datetime


class RepositoryHealthResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    repository_url: str
    stars: int | None = None
    forks: int | None = None
    open_issues: int | None = None
    last_pushed_at: datetime | None = None
    archived: bool | None = None
    fetched_at: datetime


class HealthIndicatorsResponse(BaseModel):
    security: Literal["vulnerabilities_detected", "no_known_vulnerabilities", "unknown"]
    version_freshness: Literal["up_to_date", "update_available", "ahead_of_latest", "unknown"]
    repository_maintenance: Literal["recently_active", "inactive", "archived", "unknown"]
    overall_indicator: Literal["needs_attention", "incomplete_assessment", "monitor", "healthy"]
    inactivity_threshold_days: int
    vulnerability_count: int | None = None


class ScanSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dependency_id: uuid.UUID
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    error_summary: str | None = None


class ScanListResponse(BaseModel):
    items: list[ScanSummaryResponse]
    total: int
    limit: int
    offset: int


class ScanDetailResponse(BaseModel):
    id: uuid.UUID
    dependency_id: uuid.UUID
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    error_summary: str | None = None
    package_name: str
    normalized_package_name: str
    installed_version: str
    canonical_version: str
    provider_statuses: list[ProviderStatusResponse]
    metadata: PackageMetadataResponse | None = None
    vulnerabilities: list[VulnerabilityResponse]
    repository_health: RepositoryHealthResponse | None = None
    health_indicators: HealthIndicatorsResponse
