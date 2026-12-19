import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DependencyCreateRequest(BaseModel):
    """Request body for registering a dependency in the controlled dev workspace.

    extra='forbid' ensures callers cannot inject organization_id or team_id overrides.
    """

    model_config = ConfigDict(extra="forbid")

    package_name: str = Field(..., min_length=1, max_length=255)
    installed_version: str = Field(..., min_length=1, max_length=128)


class DependencyLatestScanSummary(BaseModel):
    """Compact latest-scan assessment attached to dependency list items (avoids N+1)."""

    scan_id: uuid.UUID
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    latest_version: str | None = None
    security: Literal["vulnerabilities_detected", "no_known_vulnerabilities", "unknown"]
    version_freshness: Literal["up_to_date", "update_available", "ahead_of_latest", "unknown"]
    repository_maintenance: Literal["recently_active", "inactive", "archived", "unknown"]
    overall_indicator: Literal["needs_attention", "incomplete_assessment", "monitor", "healthy"]
    vulnerability_count: int | None = None
    stars: int | None = None
    archived: bool | None = None


class DependencyResponse(BaseModel):
    """Response representation for a registered dependency."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    team_id: uuid.UUID
    package_name: str
    normalized_package_name: str
    ecosystem: str
    installed_version: str
    canonical_version: str
    created_at: datetime
    updated_at: datetime
    latest_scan: DependencyLatestScanSummary | None = None


class DependencyListResponse(BaseModel):
    """Paginated dependency listing response."""

    items: list[DependencyResponse]
    total: int
    limit: int
    offset: int
