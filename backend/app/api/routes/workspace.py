from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, get_workspace_context
from app.database.session import get_db
from app.schemas.workspace import (
    WorkspaceActivityListResponse,
    WorkspaceSecurityListResponse,
    WorkspaceSummaryResponse,
)
from app.services.workspace_service import (
    get_workspace_summary,
    list_workspace_activity,
    list_workspace_security_findings,
)

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get(
    "/summary",
    response_model=WorkspaceSummaryResponse,
    summary="Get aggregated dependency health & recent scan summary for the active workspace",
)
def get_summary_endpoint(
    workspace: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
) -> WorkspaceSummaryResponse:
    return get_workspace_summary(db, org=workspace.organization, team=workspace.team)


@router.get(
    "/security",
    response_model=WorkspaceSecurityListResponse,
    summary="List security findings from each dependency's latest scan",
)
def list_security_findings_endpoint(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    severity: str | None = Query(default=None),
    workspace: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
) -> WorkspaceSecurityListResponse:
    items, total = list_workspace_security_findings(
        db,
        organization_id=workspace.organization.id,
        team_id=workspace.team.id,
        limit=limit,
        offset=offset,
        severity=severity,
    )
    return WorkspaceSecurityListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/activity",
    response_model=WorkspaceActivityListResponse,
    summary="List historical scan activity for the active workspace",
)
def list_activity_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status_filter: str | None = Query(default=None, alias="status"),
    workspace: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
) -> WorkspaceActivityListResponse:
    items, total = list_workspace_activity(
        db,
        organization_id=workspace.organization.id,
        team_id=workspace.team.id,
        limit=limit,
        offset=offset,
        status_filter=status_filter,
    )
    return WorkspaceActivityListResponse(items=items, total=total, limit=limit, offset=offset)
