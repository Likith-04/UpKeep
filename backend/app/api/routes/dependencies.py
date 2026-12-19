import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, get_workspace_context, require_csrf, require_roles
from app.core.logging_config import log_event
from app.database.session import get_db
from app.schemas.dependency import (
    DependencyCreateRequest,
    DependencyListResponse,
    DependencyResponse,
)
from app.services.dependency_service import (
    DependencyNotFoundError,
    DuplicateDependencyError,
    InvalidDependencyInputError,
    get_workspace_dependency,
    register_dependency,
)
from app.services.workspace_service import list_enriched_workspace_dependencies

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/dependencies", tags=["dependencies"])


@router.post(
    "",
    response_model=DependencyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a Python dependency (admin or manager)",
)
def create_dependency_endpoint(
    payload: DependencyCreateRequest,
    _csrf=Depends(require_csrf),
    workspace: WorkspaceContext = Depends(require_roles("admin", "manager")),
    db: Session = Depends(get_db),
) -> DependencyResponse:
    try:
        dependency = register_dependency(
            db,
            organization_id=workspace.organization.id,
            team_id=workspace.team.id,
            package_name=payload.package_name,
            installed_version=payload.installed_version,
        )
    except InvalidDependencyInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except DuplicateDependencyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    log_event(
        logger,
        logging.INFO,
        "dependency.registered",
        "Dependency registered",
        user_id=str(workspace.user.id),
        org_id=str(workspace.organization.id),
        team_id=str(workspace.team.id),
        dependency_id=str(dependency.id),
        package=dependency.normalized_package_name,
    )
    return DependencyResponse.model_validate(dependency)


@router.get(
    "",
    response_model=DependencyListResponse,
    summary="List dependencies in the active authorized workspace",
)
def list_dependencies_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=128),
    status_filter: str | None = Query(default=None, alias="status"),
    workspace: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
) -> DependencyListResponse:
    items, total = list_enriched_workspace_dependencies(
        db,
        organization_id=workspace.organization.id,
        team_id=workspace.team.id,
        limit=limit,
        offset=offset,
        search=search,
        status_filter=status_filter,
    )
    return DependencyListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{dependency_id}",
    response_model=DependencyResponse,
    summary="Get a dependency by ID in the active authorized workspace",
)
def get_dependency_endpoint(
    dependency_id: uuid.UUID,
    workspace: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
) -> DependencyResponse:
    try:
        dependency = get_workspace_dependency(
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

    return DependencyResponse.model_validate(dependency)
