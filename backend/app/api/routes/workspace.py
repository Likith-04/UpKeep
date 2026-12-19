from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.workspace import (
    WorkspaceActivityListResponse,
    WorkspaceSecurityListResponse,
    WorkspaceSummaryResponse,
)
from app.services.dependency_service import (
    DevWorkspaceDisabledError,
    DevWorkspaceNotConfiguredError,
    resolve_dev_workspace,
)
from app.services.workspace_service import (
    get_workspace_summary,
    list_workspace_activity,
    list_workspace_security_findings,
)

router = APIRouter(prefix="/workspace", tags=["workspace"])


def _resolve_workspace(db: Session):
    try:
        return resolve_dev_workspace(db)
    except DevWorkspaceDisabledError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except DevWorkspaceNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get(
    "/summary",
    response_model=WorkspaceSummaryResponse,
    summary="Get aggregated dependency health & recent scan summary for the dev workspace",
)
def get_summary_endpoint(db: Session = Depends(get_db)) -> WorkspaceSummaryResponse:
    org, team = _resolve_workspace(db)
    return get_workspace_summary(db, org=org, team=team)


@router.get(
    "/security",
    response_model=WorkspaceSecurityListResponse,
    summary="List security findings from each dependency's latest scan",
)
def list_security_findings_endpoint(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    severity: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> WorkspaceSecurityListResponse:
    org, team = _resolve_workspace(db)
    items, total = list_workspace_security_findings(
        db,
        organization_id=org.id,
        team_id=team.id,
        limit=limit,
        offset=offset,
        severity=severity,
    )
    return WorkspaceSecurityListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/activity",
    response_model=WorkspaceActivityListResponse,
    summary="List historical scan activity for the dev workspace",
)
def list_activity_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> WorkspaceActivityListResponse:
    org, team = _resolve_workspace(db)
    items, total = list_workspace_activity(
        db,
        organization_id=org.id,
        team_id=team.id,
        limit=limit,
        offset=offset,
        status_filter=status_filter,
    )
    return WorkspaceActivityListResponse(items=items, total=total, limit=limit, offset=offset)
