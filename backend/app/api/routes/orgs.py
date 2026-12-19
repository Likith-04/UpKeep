import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedSession, get_current_session, require_csrf
from app.core.logging_config import log_event
from app.database.session import get_db
from app.models import OrganizationMembership
from app.schemas.auth import (
    ActiveWorkspaceResponse,
    AddMemberRequest,
    CreateOrganizationRequest,
    CreateTeamRequest,
    MemberResponse,
    OrgSettingsResponse,
    OrgSettingsUpdateRequest,
    SwitchWorkspaceRequest,
    TeamSummary,
)
from app.services.auth_service import (
    DuplicateSlugError,
    MembershipValidationError,
    ResourceNotFoundError,
    WorkspaceAccessDeniedError,
    assign_org_member,
    create_org_team,
    create_organization_with_initial_team,
    list_org_members,
    list_user_organizations,
    switch_active_workspace,
    update_org_settings,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/orgs", tags=["organizations"])


def _require_org_role(
    db: Session,
    *,
    user_id: uuid.UUID,
    org_id: uuid.UUID,
    require_admin: bool = False,
) -> OrganizationMembership:
    mem = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org_id,
            OrganizationMembership.user_id == user_id,
        )
    )
    if mem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )
    if require_admin and mem.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization admin permissions required.",
        )
    return mem


@router.post(
    "",
    response_model=ActiveWorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an organization and initial team (creator becomes admin)",
)
def create_organization_endpoint(
    payload: CreateOrganizationRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ActiveWorkspaceResponse:
    try:
        workspace = create_organization_with_initial_team(
            db,
            user=auth.user,
            user_session=auth.session,
            organization_name=payload.organization_name,
            organization_slug=payload.organization_slug,
            team_name=payload.team_name,
            team_slug=payload.team_slug,
        )
    except MembershipValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except DuplicateSlugError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    log_event(
        logger,
        logging.INFO,
        "org.created",
        "Organization and initial team created",
        user_id=str(auth.user.id),
        org_id=str(workspace.organization_id),
        team_id=str(workspace.team_id),
    )
    return workspace


@router.post(
    "/active",
    response_model=ActiveWorkspaceResponse,
    summary="Switch the active organization and team for the current session",
)
def switch_workspace_endpoint(
    payload: SwitchWorkspaceRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ActiveWorkspaceResponse:
    try:
        return switch_active_workspace(
            db,
            user_session=auth.session,
            organization_id=payload.organization_id,
            team_id=payload.team_id,
        )
    except WorkspaceAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/{org_id}/teams",
    response_model=list[TeamSummary],
    summary="List authorized teams within an organization",
)
def list_teams_endpoint(
    org_id: uuid.UUID,
    auth: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> list[TeamSummary]:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=False)
    for org in list_user_organizations(db, user_id=auth.user.id):
        if org.organization_id == org_id:
            return org.teams
    return []


@router.post(
    "/{org_id}/teams",
    response_model=TeamSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Create a team inside an organization (admin only)",
)
def create_team_endpoint(
    org_id: uuid.UUID,
    payload: CreateTeamRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TeamSummary:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        team = create_org_team(db, organization_id=org_id, name=payload.name, slug=payload.slug)
    except MembershipValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except DuplicateSlugError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return TeamSummary(
        id=team.id,
        organization_id=team.organization_id,
        name=team.name,
        slug=team.slug,
        role="admin",
    )


@router.get(
    "/{org_id}/members",
    response_model=list[MemberResponse],
    summary="List organization members (admin only)",
)
def list_members_endpoint(
    org_id: uuid.UUID,
    auth: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> list[MemberResponse]:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    return list_org_members(db, organization_id=org_id)


@router.post(
    "/{org_id}/members",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign an existing verified user to the organization and teams (admin only)",
)
def assign_member_endpoint(
    org_id: uuid.UUID,
    payload: AddMemberRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MemberResponse:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        member = assign_org_member(
            db,
            organization_id=org_id,
            email=payload.email,
            role=payload.role,
            team_ids=payload.team_ids,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except MembershipValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    log_event(
        logger,
        logging.INFO,
        "org.member_assigned",
        "Organization member role updated",
        actor_user_id=str(auth.user.id),
        target_user_id=str(member.user_id),
        org_id=str(org_id),
        role=member.role,
    )
    return member


@router.patch(
    "/{org_id}/settings",
    response_model=OrgSettingsResponse,
    summary="Update organization automated scan settings (admin only)",
)
def update_org_settings_endpoint(
    org_id: uuid.UUID,
    payload: OrgSettingsUpdateRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> OrgSettingsResponse:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        org = update_org_settings(
            db,
            organization_id=org_id,
            scan_interval_hours=payload.scan_interval_hours,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return OrgSettingsResponse(
        organization_id=org.id,
        scan_interval_hours=org.scan_interval_hours,
    )
