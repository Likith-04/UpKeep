import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.dependency import (
    DependencyCreateRequest,
    DependencyListResponse,
    DependencyResponse,
)
from app.services.dependency_service import (
    DependencyNotFoundError,
    DevWorkspaceDisabledError,
    DevWorkspaceNotConfiguredError,
    DuplicateDependencyError,
    InvalidDependencyInputError,
    get_workspace_dependency,
    register_dependency,
    resolve_dev_workspace,
)
from app.services.workspace_service import list_enriched_workspace_dependencies

router = APIRouter(prefix="/dependencies", tags=["dependencies"])


def _resolve_workspace_or_http_error(db: Session):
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


@router.post(
    "",
    response_model=DependencyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a Python dependency (dev workspace)",
)
def create_dependency_endpoint(
    payload: DependencyCreateRequest,
    db: Session = Depends(get_db),
) -> DependencyResponse:
    """Validate, normalize, and register a dependency in the controlled dev workspace.

    Does not verify package existence on PyPI (provider integration begins in M3).
    """
    org, team = _resolve_workspace_or_http_error(db)
    try:
        dependency = register_dependency(
            db,
            organization_id=org.id,
            team_id=team.id,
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

    return DependencyResponse.model_validate(dependency)


@router.get(
    "",
    response_model=DependencyListResponse,
    summary="List dependencies in the dev workspace",
)
def list_dependencies_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=128),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> DependencyListResponse:
    org, team = _resolve_workspace_or_http_error(db)
    items, total = list_enriched_workspace_dependencies(
        db,
        organization_id=org.id,
        team_id=team.id,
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
    summary="Get a dependency by ID (dev workspace)",
)
def get_dependency_endpoint(
    dependency_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DependencyResponse:
    org, team = _resolve_workspace_or_http_error(db)
    try:
        dependency = get_workspace_dependency(
            db,
            organization_id=org.id,
            team_id=team.id,
            dependency_id=dependency_id,
        )
    except DependencyNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return DependencyResponse.model_validate(dependency)
