import hmac
import logging
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import log_event
from app.database.session import get_db
from app.models import Organization, Team, User, UserSession
from app.schemas.auth import Role
from app.services.auth_service import (
    get_valid_session,
    list_user_organizations,
    resolve_active_workspace,
)
from app.services.demo_auth_service import is_demo_session_still_valid

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuthenticatedSession:
    user: User
    session: UserSession


@dataclass(frozen=True)
class WorkspaceContext:
    user: User
    session: UserSession
    organization: Organization
    team: Team
    role: Role


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedSession:
    """Validate opaque server-side session from HttpOnly cookie."""
    raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    result = get_valid_session(db, raw_token=raw_token)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    user_session, user = result
    if not is_demo_session_still_valid(db, user):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Demo session is no longer active.",
        )
    return AuthenticatedSession(user=user, session=user_session)


def require_csrf(
    request: Request,
    auth: AuthenticatedSession = Depends(get_current_session),
) -> AuthenticatedSession:
    """Enforce synchronizer CSRF header on all state-changing cookie-authenticated requests."""
    provided = request.headers.get("X-CSRF-Token")
    if not provided or not hmac.compare_digest(provided, auth.session.csrf_token):
        log_event(
            logger,
            logging.WARNING,
            "auth.csrf_rejected",
            "CSRF token validation failed",
            user_id=str(auth.user.id),
            path=request.url.path,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
    return auth


def get_workspace_context(
    auth: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> WorkspaceContext:
    """Resolve and verify the user's active authorized organization, team, and role."""
    orgs = list_user_organizations(db, user_id=auth.user.id)
    active = resolve_active_workspace(db, user_session=auth.session, organizations=orgs)
    if active is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No authorized workspace available. Create or join an organization first.",
        )
    org = db.get(Organization, active.organization_id)
    team = db.get(Team, active.team_id)
    if org is None or team is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active workspace is no longer available.",
        )
    return WorkspaceContext(
        user=auth.user,
        session=auth.session,
        organization=org,
        team=team,
        role=active.role,
    )


def require_roles(*allowed_roles: Role) -> Callable[..., WorkspaceContext]:
    """Enforce RBAC role check on the backend for the active workspace."""
    allowed = frozenset(allowed_roles)

    def _checker(
        request: Request,
        workspace: WorkspaceContext = Depends(get_workspace_context),
    ) -> WorkspaceContext:
        if workspace.role not in allowed:
            log_event(
                logger,
                logging.WARNING,
                "authz.denied",
                "Role denied for endpoint",
                user_id=str(workspace.user.id),
                org_id=str(workspace.organization.id),
                team_id=str(workspace.team.id),
                role=workspace.role,
                path=request.url.path,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return workspace

    return _checker
