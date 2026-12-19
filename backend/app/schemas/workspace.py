import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.scan import ProviderStatusResponse


class WorkspaceActivityItem(BaseModel):
    scan_id: uuid.UUID
    dependency_id: uuid.UUID
    package_name: str
    normalized_package_name: str
    installed_version: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    duration_ms: int | None = None
    error_summary: str | None = None
    provider_statuses: list[ProviderStatusResponse]


class WorkspaceActivityListResponse(BaseModel):
    items: list[WorkspaceActivityItem]
    total: int
    limit: int
    offset: int


class WorkspaceSecurityFinding(BaseModel):
    id: uuid.UUID
    scan_id: uuid.UUID
    dependency_id: uuid.UUID
    package_name: str
    normalized_package_name: str
    installed_version: str
    advisory_id: str
    severity: str | None = None
    summary: str | None = None
    affected_ranges: list[dict[str, Any]]
    references: list[dict[str, Any]]
    scanned_at: datetime
    is_latest_scan: bool = True


class WorkspaceSecurityListResponse(BaseModel):
    items: list[WorkspaceSecurityFinding]
    total: int
    limit: int
    offset: int


class WorkspaceSummaryResponse(BaseModel):
    organization_name: str
    organization_slug: str
    team_name: str
    team_slug: str
    app_version: str
    environment: str
    total_dependencies: int
    requiring_attention: int
    with_known_vulnerabilities: int
    updates_available: int
    incomplete_assessments: int
    never_scanned: int
    healthy_dependencies: int
    osv_clean_verified: int
    recent_scans: list[WorkspaceActivityItem]
