import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedSession, get_current_session, require_csrf
from app.core.logging_config import log_event
from app.database.session import get_db
from app.models import OrganizationMembership
from app.schemas.auth import (
    ActiveWorkspaceResponse,
    AddMemberRequest,
    CreateJoinCodeRequest,
    CreateOrganizationRequest,
    CreateTeamRequest,
    JoinCodeCreatedResponse,
    JoinCodeResponse,
    MemberResponse,
    OrgSettingsResponse,
    OrgSettingsUpdateRequest,
    RedeemJoinCodeRequest,
    RedeemJoinCodeResponse,
    SwitchWorkspaceRequest,
    TeamSummary,
    UpdateMemberRequest,
)
from app.services.auth_service import (
    DuplicateMembershipError,
    DuplicateSlugError,
    MembershipValidationError,
    ResourceNotFoundError,
    WorkspaceAccessDeniedError,
    add_org_member,
    create_org_team,
    create_organization_with_initial_team,
    list_org_members,
    list_user_organizations,
    remove_org_member,
    switch_active_workspace,
    update_org_member,
    update_org_settings,
)
from app.services.join_code_service import (
    InvalidJoinCodeError,
    JoinCodeConflictError,
    JoinCodeNotFoundError,
    JoinCodeRateLimitedError,
    JoinCodeValidationError,
    create_join_code,
    list_join_codes,
    redeem_join_code,
    replace_join_code,
    revoke_join_code,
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
    from app.models import Organization, User

    user = db.get(User, user_id)
    org = db.get(Organization, org_id)
    if user is None or org is None or (user.auth_provider == "demo") != bool(org.is_demo):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )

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
    except WorkspaceAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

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
    "/join",
    response_model=RedeemJoinCodeResponse,
    summary="Redeem a team-specific join code to join as Member",
)
def redeem_join_code_endpoint(
    payload: RedeemJoinCodeRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> RedeemJoinCodeResponse:
    try:
        return redeem_join_code(
            db,
            user=auth.user,
            user_session=auth.session,
            raw_code=payload.code,
        )
    except JoinCodeRateLimitedError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except InvalidJoinCodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except JoinCodeConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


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
    except WorkspaceAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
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
    summary="Add an existing registered user to the organization as Member or Manager (admin only)",
)
def add_member_endpoint(
    org_id: uuid.UUID,
    payload: AddMemberRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MemberResponse:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        member = add_org_member(
            db,
            organization_id=org_id,
            email=payload.email,
            role=payload.role,
            team_ids=payload.team_ids,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DuplicateMembershipError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except MembershipValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except WorkspaceAccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    log_event(
        logger,
        logging.INFO,
        "org.member_added",
        "Organization member added",
        actor_user_id=str(auth.user.id),
        target_user_id=str(member.user_id),
        org_id=str(org_id),
        role=member.role,
    )
    return member


@router.patch(
    "/{org_id}/members/{target_user_id}",
    response_model=MemberResponse,
    summary="Promote/demote a Member/Manager or update their team assignments (admin only)",
)
def update_member_endpoint(
    org_id: uuid.UUID,
    target_user_id: uuid.UUID,
    payload: UpdateMemberRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MemberResponse:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        member = update_org_member(
            db,
            organization_id=org_id,
            target_user_id=target_user_id,
            actor_user_id=auth.user.id,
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
        "org.member_updated",
        "Organization member role/teams updated",
        actor_user_id=str(auth.user.id),
        target_user_id=str(target_user_id),
        org_id=str(org_id),
        role=member.role,
    )
    return member


@router.delete(
    "/{org_id}/members/{target_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a non-Admin member from the organization (admin only)",
)
def remove_member_endpoint(
    org_id: uuid.UUID,
    target_user_id: uuid.UUID,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        remove_org_member(
            db,
            organization_id=org_id,
            target_user_id=target_user_id,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except MembershipValidationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    log_event(
        logger,
        logging.INFO,
        "org.member_removed",
        "Organization member removed",
        actor_user_id=str(auth.user.id),
        target_user_id=str(target_user_id),
        org_id=str(org_id),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{org_id}/join-codes",
    response_model=list[JoinCodeResponse],
    summary="List team join-code metadata (admin only; never returns plaintext)",
)
def list_join_codes_endpoint(
    org_id: uuid.UUID,
    auth: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> list[JoinCodeResponse]:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    return list_join_codes(db, organization_id=org_id)


@router.post(
    "/{org_id}/join-codes",
    response_model=JoinCodeCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a team-specific Member join code (plaintext returned once, admin only)",
)
def create_join_code_endpoint(
    org_id: uuid.UUID,
    payload: CreateJoinCodeRequest,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> JoinCodeCreatedResponse:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        return create_join_code(
            db,
            organization_id=org_id,
            team_id=payload.team_id,
            created_by_user_id=auth.user.id,
            expires_in_hours=payload.expires_in_hours,
            max_redemptions=payload.max_redemptions,
        )
    except JoinCodeValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


@router.delete(
    "/{org_id}/join-codes/{code_id}",
    response_model=JoinCodeResponse,
    summary="Revoke a team join code (admin only)",
)
def revoke_join_code_endpoint(
    org_id: uuid.UUID,
    code_id: uuid.UUID,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> JoinCodeResponse:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        return revoke_join_code(
            db,
            organization_id=org_id,
            code_id=code_id,
            actor_user_id=auth.user.id,
        )
    except JoinCodeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{org_id}/join-codes/{code_id}/replace",
    response_model=JoinCodeCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Revoke an existing join code and issue a fresh replacement (admin only)",
)
def replace_join_code_endpoint(
    org_id: uuid.UUID,
    code_id: uuid.UUID,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> JoinCodeCreatedResponse:
    _require_org_role(db, user_id=auth.user.id, org_id=org_id, require_admin=True)
    try:
        return replace_join_code(
            db,
            organization_id=org_id,
            code_id=code_id,
            actor_user_id=auth.user.id,
        )
    except JoinCodeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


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
