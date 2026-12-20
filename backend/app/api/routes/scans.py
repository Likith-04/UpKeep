import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, get_workspace_context, require_csrf, require_roles
from app.database.session import get_db
from app.schemas.scan import ScanDetailResponse, ScanListResponse
from app.services.demo_auth_service import DemoScanRateLimitedError, check_demo_scan_limit
from app.services.dependency_service import (
    DependencyNotFoundError,
    get_workspace_dependency,
)
from app.services.scan_service import (
    ScanAlreadyInProgressError,
    ScanNotFoundError,
    execute_dependency_scan,
    get_dependency_scan_detail,
    get_latest_dependency_scan_detail,
    list_dependency_scans,
)

router = APIRouter(prefix="/dependencies/{dependency_id}/scans", tags=["scans"])


def _resolve_dependency(
    db: Session,
    workspace: WorkspaceContext,
    dependency_id: uuid.UUID,
):
    try:
        return get_workspace_dependency(
            db,
            organization_id=workspace.organization.id,
            team_id=workspace.team.id,
            dependency_id=dependency_id,
        )
    except DependencyNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post(
    "",
    response_model=ScanDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Trigger a synchronous 3-provider dependency scan (admin or manager)",
)
def trigger_scan_endpoint(
    dependency_id: uuid.UUID,
    _csrf=Depends(require_csrf),
    workspace: WorkspaceContext = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> ScanDetailResponse:
    dependency = _resolve_dependency(db, workspace, dependency_id)
    try:
        check_demo_scan_limit(db, organization=workspace.organization)
    except DemoScanRateLimitedError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    # Close read transaction before execute_dependency_scan opens its own short TXs.
    db.close()

    try:
        return execute_dependency_scan(dependency=dependency)
    except ScanAlreadyInProgressError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=ScanListResponse,
    summary="List paginated scan history for a dependency",
)
def list_scans_endpoint(
    dependency_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    workspace: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
) -> ScanListResponse:
    dependency = _resolve_dependency(db, workspace, dependency_id)
    items, total = list_dependency_scans(
        db,
        dependency_id=dependency.id,
        limit=limit,
        offset=offset,
    )
    return ScanListResponse(items=items, total=total, limit=limit, offset=offset)


# IMPORTANT: Define '/latest' BEFORE '/{scan_id}' so 'latest' is never parsed as a UUID.
@router.get(
    "/latest",
    response_model=ScanDetailResponse,
    summary="Get the latest scan and normalized results for a dependency",
)
def get_latest_scan_endpoint(
    dependency_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
) -> ScanDetailResponse:
    dependency = _resolve_dependency(db, workspace, dependency_id)
    try:
        return get_latest_dependency_scan_detail(db, dependency=dependency)
    except ScanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{scan_id}",
    response_model=ScanDetailResponse,
    summary="Get a specific scan and its normalized results",
)
def get_scan_endpoint(
    dependency_id: uuid.UUID,
    scan_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
) -> ScanDetailResponse:
    dependency = _resolve_dependency(db, workspace, dependency_id)
    try:
        return get_dependency_scan_detail(db, dependency=dependency, scan_id=scan_id)
    except ScanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
