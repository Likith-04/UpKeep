import hashlib
import logging
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from authlib.integrations.httpx_client import OAuth2Client
from authlib.jose import JsonWebKey, jwt
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import log_event
from app.models import (
    OAuthState,
    Organization,
    OrganizationMembership,
    Team,
    TeamMembership,
    User,
    UserSession,
)
from app.schemas.auth import (
    ActiveWorkspaceResponse,
    MemberResponse,
    OrganizationMembershipSummary,
    Role,
    TeamSummary,
)

logger = logging.getLogger(__name__)

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})
GOOGLE_SCOPES = "openid email profile"

SLUG_RE = re.compile(r"[^a-z0-9]+")


class OAuthNotConfiguredError(Exception):
    """Raised when Google OAuth credentials are missing."""


class InvalidOAuthStateError(Exception):
    """Raised when an OAuth state token is missing, expired, or already consumed."""


class OAuthVerificationError(Exception):
    """Raised when Google token exchange or ID token verification fails."""


class WorkspaceAccessDeniedError(Exception):
    """Raised when a user attempts to access or switch to an unauthorized workspace."""


class MembershipValidationError(Exception):
    """Raised for invalid membership or role-assignment operations."""


class DuplicateMembershipError(Exception):
    """Raised when attempting to directly add a user who already belongs to the organization."""


class DuplicateSlugError(Exception):
    """Raised when an organization or team slug already exists."""


class ResourceNotFoundError(Exception):
    """Raised when a requested user, organization, or team cannot be found."""


def hash_token(raw_token: str) -> str:
    """Return lowercase SHA-256 hex digest for storing opaque session/state tokens."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def normalize_slug(raw: str) -> str:
    slug = SLUG_RE.sub("-", raw.strip().lower()).strip("-")
    if len(slug) < 2:
        raise MembershipValidationError("Slug must contain at least 2 alphanumeric characters.")
    return slug[:120]


def sanitize_redirect_path(path: str | None) -> str:
    """Allow only single-leading-slash relative paths to prevent open redirects."""
    if not path or not path.startswith("/") or path.startswith("//"):
        return "/"
    if "\\" in path or "://" in path or any(ord(ch) < 32 for ch in path):
        return "/"
    return path[:255]


def create_oauth_state(session: Session, *, redirect_path: str = "/") -> tuple[str, str]:
    raw_state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.OAUTH_STATE_TTL_MINUTES)
    row = OAuthState(
        state_hash=hash_token(raw_state),
        nonce=nonce,
        redirect_path=sanitize_redirect_path(redirect_path),
        expires_at=expires_at,
    )
    session.add(row)
    session.commit()
    return raw_state, nonce


def consume_oauth_state(session: Session, raw_state: str | None) -> OAuthState:
    if not raw_state or not raw_state.strip():
        raise InvalidOAuthStateError("Missing OAuth state parameter.")
    now = datetime.now(UTC)
    row = session.scalar(
        select(OAuthState).where(
            OAuthState.state_hash == hash_token(raw_state.strip()),
            OAuthState.consumed_at.is_(None),
            OAuthState.expires_at > now,
        )
    )
    if row is None:
        raise InvalidOAuthStateError("Invalid or expired OAuth state.")
    row.consumed_at = now
    session.commit()
    return row


def build_google_authorize_url(*, state: str, nonce: str) -> str:
    if not settings.google_oauth_configured:
        raise OAuthNotConfiguredError("Google OAuth is not configured on this server.")
    client = OAuth2Client(
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        redirect_uri=settings.GOOGLE_REDIRECT_URI,
        scope=GOOGLE_SCOPES,
    )
    uri, _ = client.create_authorization_url(
        GOOGLE_AUTH_ENDPOINT,
        state=state,
        nonce=nonce,
        prompt="select_account",
    )
    return uri


def exchange_google_code_and_verify_id_token(*, code: str, nonce: str) -> dict[str, Any]:
    """Exchange OAuth code and cryptographically verify Google OIDC ID token via Authlib."""
    if not settings.google_oauth_configured:
        raise OAuthNotConfiguredError("Google OAuth is not configured on this server.")
    if not code or not code.strip():
        raise OAuthVerificationError("Missing authorization code.")

    try:
        with OAuth2Client(
            client_id=settings.GOOGLE_CLIENT_ID,
            client_secret=settings.GOOGLE_CLIENT_SECRET,
            redirect_uri=settings.GOOGLE_REDIRECT_URI,
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        ) as oauth_client:
            token_response = oauth_client.fetch_token(
                GOOGLE_TOKEN_ENDPOINT,
                code=code.strip(),
            )
    except Exception as exc:
        log_event(
            logger,
            logging.WARNING,
            "auth.token_exchange_failed",
            "Google token exchange failed",
            error_type=type(exc).__name__,
        )
        raise OAuthVerificationError("Failed to exchange authorization code with Google.") from exc

    id_token = token_response.get("id_token")
    if not isinstance(id_token, str) or not id_token.strip():
        raise OAuthVerificationError("Google token response did not include an ID token.")

    try:
        with httpx.Client(timeout=settings.HTTP_TIMEOUT_SECONDS) as http_client:
            jwks_resp = http_client.get(GOOGLE_JWKS_URL)
            jwks_resp.raise_for_status()
            jwks = JsonWebKey.import_key_set(jwks_resp.json())

        claims = jwt.decode(id_token, jwks)
        claims.validate()
    except Exception as exc:
        log_event(
            logger,
            logging.WARNING,
            "auth.id_token_invalid",
            "Google ID token validation failed",
            error_type=type(exc).__name__,
        )
        raise OAuthVerificationError("Invalid Google ID token signature or expiration.") from exc

    issuer = claims.get("iss")
    audience = claims.get("aud")
    token_nonce = claims.get("nonce")
    subject = claims.get("sub")
    email = claims.get("email")
    email_verified = claims.get("email_verified")

    if issuer not in GOOGLE_ISSUERS:
        raise OAuthVerificationError("Unexpected Google ID token issuer.")
    if isinstance(audience, list):
        valid_aud = settings.GOOGLE_CLIENT_ID in audience
    else:
        valid_aud = audience == settings.GOOGLE_CLIENT_ID
    if not valid_aud:
        raise OAuthVerificationError("Google ID token audience mismatch.")
    if not isinstance(token_nonce, str) or not secrets.compare_digest(token_nonce, nonce):
        raise OAuthVerificationError("Google ID token nonce mismatch.")
    if not isinstance(subject, str) or not subject.strip():
        raise OAuthVerificationError("Google ID token missing subject identifier.")
    if not isinstance(email, str) or not email.strip():
        raise OAuthVerificationError("Google ID token missing email address.")
    if email_verified is not True:
        raise OAuthVerificationError("Google account email must be verified.")

    return dict(claims)


def upsert_google_user(session: Session, *, claims: dict[str, Any]) -> User:
    """Create or update a user keyed stably by ('google', sub)."""
    subject = str(claims["sub"]).strip()
    email = str(claims["email"]).strip().lower()
    email_verified = bool(claims.get("email_verified") is True)
    if not email_verified:
        raise OAuthVerificationError("Verified email is required to sign in.")
    display_name = str(claims.get("name") or email.split("@")[0]).strip()[:255] or email
    raw_picture = claims.get("picture")
    picture_url = (
        str(raw_picture).strip()
        if isinstance(raw_picture, str) and raw_picture.strip().startswith("https://")
        else None
    )

    user = session.scalar(
        select(User).where(
            User.auth_provider == "google",
            User.external_subject == subject,
        )
    )
    if user is None:
        user = User(
            auth_provider="google",
            external_subject=subject,
            email=email,
            email_verified=email_verified,
            display_name=display_name,
            picture_url=picture_url,
        )
        session.add(user)
    else:
        user.email = email
        user.email_verified = email_verified
        user.display_name = display_name
        user.picture_url = picture_url

    session.commit()
    session.refresh(user)
    return user


def list_user_organizations(
    session: Session,
    *,
    user_id: uuid.UUID,
) -> list[OrganizationMembershipSummary]:
    """Return all organizations and authorized teams for a user.

    Enforces strict sandbox isolation: demo users only ever see is_demo=True orgs;
    Google OAuth users only ever see is_demo=False orgs.
    """
    user = session.get(User, user_id)
    if user is None:
        return []
    expect_demo = user.auth_provider == "demo"

    org_rows = session.execute(
        select(OrganizationMembership, Organization)
        .join(Organization, Organization.id == OrganizationMembership.organization_id)
        .where(
            OrganizationMembership.user_id == user_id,
            Organization.is_demo.is_(expect_demo),
        )
        .order_by(Organization.name.asc(), Organization.id.asc())
    ).all()

    summaries: list[OrganizationMembershipSummary] = []
    for org_mem, org in org_rows:
        if org_mem.role == "admin":
            teams = session.scalars(
                select(Team)
                .where(Team.organization_id == org.id)
                .order_by(Team.name.asc(), Team.id.asc())
            ).all()
            team_summaries = [
                TeamSummary(
                    id=t.id,
                    organization_id=t.organization_id,
                    name=t.name,
                    slug=t.slug,
                    role="admin",
                )
                for t in teams
            ]
        else:
            team_rows = session.execute(
                select(TeamMembership, Team)
                .join(Team, Team.id == TeamMembership.team_id)
                .where(
                    TeamMembership.organization_id == org.id,
                    TeamMembership.user_id == user_id,
                )
                .order_by(Team.name.asc(), Team.id.asc())
            ).all()
            team_summaries = []
            for tm, t in team_rows:
                effective_role: Role = "member" if tm.role == "admin" else tm.role  # type: ignore[assignment]
                team_summaries.append(
                    TeamSummary(
                        id=t.id,
                        organization_id=t.organization_id,
                        name=t.name,
                        slug=t.slug,
                        role=effective_role,
                    )
                )

        summaries.append(
            OrganizationMembershipSummary(
                organization_id=org.id,
                organization_name=org.name,
                organization_slug=org.slug,
                role=org_mem.role,  # type: ignore[arg-type]
                scan_interval_hours=org.scan_interval_hours,
                is_demo=bool(org.is_demo),
                teams=team_summaries,
            )
        )
    return summaries


def create_session(session: Session, *, user_id: uuid.UUID) -> tuple[UserSession, str]:
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(hours=settings.SESSION_TTL_HOURS)

    active_org_id: uuid.UUID | None = None
    active_team_id: uuid.UUID | None = None
    orgs = list_user_organizations(session, user_id=user_id)
    for org in orgs:
        if org.teams:
            active_org_id = org.organization_id
            active_team_id = org.teams[0].id
            break

    user_session = UserSession(
        user_id=user_id,
        token_hash=hash_token(raw_token),
        csrf_token=csrf_token,
        active_organization_id=active_org_id,
        active_team_id=active_team_id,
        expires_at=expires_at,
    )
    session.add(user_session)
    session.commit()
    session.refresh(user_session)
    return user_session, raw_token


def get_valid_session(session: Session, *, raw_token: str | None) -> tuple[UserSession, User] | None:
    if not raw_token or not raw_token.strip():
        return None
    now = datetime.now(UTC)
    row = session.execute(
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.token_hash == hash_token(raw_token.strip()),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    ).first()
    if row is None:
        return None
    return row[0], row[1]


def revoke_session(session: Session, *, user_session: UserSession) -> None:
    user_session.revoked_at = datetime.now(UTC)
    session.commit()


def resolve_active_workspace(
    session: Session,
    *,
    user_session: UserSession,
    organizations: list[OrganizationMembershipSummary] | None = None,
) -> ActiveWorkspaceResponse | None:
    orgs = organizations if organizations is not None else list_user_organizations(
        session, user_id=user_session.user_id
    )
    if user_session.active_organization_id and user_session.active_team_id:
        for org in orgs:
            if org.organization_id == user_session.active_organization_id:
                for t in org.teams:
                    if t.id == user_session.active_team_id:
                        return ActiveWorkspaceResponse(
                            organization_id=org.organization_id,
                            organization_name=org.organization_name,
                            organization_slug=org.organization_slug,
                            team_id=t.id,
                            team_name=t.name,
                            team_slug=t.slug,
                            role=t.role,
                            scan_interval_hours=org.scan_interval_hours,
                            is_demo=org.is_demo,
                        )

    for org in orgs:
        if org.teams:
            t = org.teams[0]
            user_session.active_organization_id = org.organization_id
            user_session.active_team_id = t.id
            session.commit()
            return ActiveWorkspaceResponse(
                organization_id=org.organization_id,
                organization_name=org.organization_name,
                organization_slug=org.organization_slug,
                team_id=t.id,
                team_name=t.name,
                team_slug=t.slug,
                role=t.role,
                scan_interval_hours=org.scan_interval_hours,
                is_demo=org.is_demo,
            )
    return None


def switch_active_workspace(
    session: Session,
    *,
    user_session: UserSession,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
) -> ActiveWorkspaceResponse:
    orgs = list_user_organizations(session, user_id=user_session.user_id)
    for org in orgs:
        if org.organization_id == organization_id:
            for t in org.teams:
                if t.id == team_id:
                    user_session.active_organization_id = organization_id
                    user_session.active_team_id = team_id
                    session.commit()
                    return ActiveWorkspaceResponse(
                        organization_id=org.organization_id,
                        organization_name=org.organization_name,
                        organization_slug=org.organization_slug,
                        team_id=t.id,
                        team_name=t.name,
                        team_slug=t.slug,
                        role=t.role,
                        scan_interval_hours=org.scan_interval_hours,
                        is_demo=org.is_demo,
                    )
    raise WorkspaceAccessDeniedError("You are not authorized to access the requested workspace.")


def create_organization_with_initial_team(
    session: Session,
    *,
    user: User,
    user_session: UserSession,
    organization_name: str,
    organization_slug: str | None,
    team_name: str,
    team_slug: str | None,
) -> ActiveWorkspaceResponse:
    if user.auth_provider == "demo":
        raise WorkspaceAccessDeniedError("Demo accounts cannot create unrelated organizations.")
    org_name = organization_name.strip()
    tm_name = team_name.strip()
    if len(org_name) < 2 or len(tm_name) < 2:
        raise MembershipValidationError("Organization and team names must be at least 2 characters.")
    final_org_slug = normalize_slug(organization_slug or org_name)
    final_team_slug = normalize_slug(team_slug or tm_name)

    try:
        org = Organization(
            name=org_name,
            slug=final_org_slug,
            scan_interval_hours=settings.DEFAULT_SCAN_INTERVAL_HOURS,
        )
        session.add(org)
        session.flush()

        team = Team(
            organization_id=org.id,
            name=tm_name,
            slug=final_team_slug,
        )
        session.add(team)
        session.flush()

        session.add(
            OrganizationMembership(
                organization_id=org.id,
                user_id=user.id,
                role="admin",
            )
        )
        session.flush()
        session.add(
            TeamMembership(
                organization_id=org.id,
                team_id=team.id,
                user_id=user.id,
                role="admin",
            )
        )

        user_session.active_organization_id = org.id
        user_session.active_team_id = team.id
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DuplicateSlugError("An organization with this slug already exists.") from exc

    return ActiveWorkspaceResponse(
        organization_id=org.id,
        organization_name=org.name,
        organization_slug=org.slug,
        team_id=team.id,
        team_name=team.name,
        team_slug=team.slug,
        role="admin",
        scan_interval_hours=org.scan_interval_hours,
    )


def create_org_team(
    session: Session,
    *,
    organization_id: uuid.UUID,
    name: str,
    slug: str | None,
) -> Team:
    team_name = name.strip()
    if len(team_name) < 2:
        raise MembershipValidationError("Team name must be at least 2 characters.")
    team_slug = normalize_slug(slug or team_name)
    try:
        team = Team(organization_id=organization_id, name=team_name, slug=team_slug)
        session.add(team)
        session.commit()
        session.refresh(team)
        return team
    except IntegrityError as exc:
        session.rollback()
        raise DuplicateSlugError("A team with this slug already exists in this organization.") from exc


def list_org_members(session: Session, *, organization_id: uuid.UUID) -> list[MemberResponse]:
    rows = session.execute(
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(OrganizationMembership.organization_id == organization_id)
        .order_by(User.email.asc())
    ).all()

    team_rows = session.execute(
        select(TeamMembership.user_id, TeamMembership.team_id).where(
            TeamMembership.organization_id == organization_id
        )
    ).all()
    teams_by_user: dict[uuid.UUID, list[uuid.UUID]] = {}
    for uid, tid in team_rows:
        teams_by_user.setdefault(uid, []).append(tid)

    return [
        MemberResponse(
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=org_mem.role,  # type: ignore[arg-type]
            team_ids=teams_by_user.get(user.id, []),
            created_at=org_mem.created_at,
        )
        for org_mem, user in rows
    ]


def _validate_org_teams(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_ids: list[uuid.UUID],
) -> list[uuid.UUID]:
    if not team_ids:
        return []
    found_teams = session.scalars(
        select(Team).where(
            Team.organization_id == organization_id,
            Team.id.in_(team_ids),
        )
    ).all()
    found_ids = {t.id for t in found_teams}
    missing = [str(tid) for tid in team_ids if tid not in found_ids]
    if missing:
        raise MembershipValidationError("One or more team IDs do not belong to this organization.")
    return sorted(found_ids)


def add_org_member(
    session: Session,
    *,
    organization_id: uuid.UUID,
    email: str,
    role: Role,
    team_ids: list[uuid.UUID],
) -> MemberResponse:
    """Strictly add a registered user who is NOT yet in the organization (Member/Manager only)."""
    if role not in ("member", "manager"):
        raise MembershipValidationError("Only 'member' or 'manager' roles can be assigned directly.")
    if not team_ids:
        raise MembershipValidationError("Select at least one team inside this organization.")

    clean_email = email.strip().lower()
    org = session.get(Organization, organization_id)
    if org is None:
        raise ResourceNotFoundError("Organization not found.")

    # Never mix demo and Google OAuth identities inside the same organization.
    expected_provider = "demo" if org.is_demo else "google"
    user = session.scalar(
        select(User).where(
            func.lower(User.email) == clean_email,
            User.auth_provider == expected_provider,
        )
    )
    if user is None:
        # Check if a mismatched-provider user exists solely to block cross-sandbox addition safely.
        mismatched = session.scalar(select(User).where(func.lower(User.email) == clean_email))
        if mismatched is not None:
            raise WorkspaceAccessDeniedError(
                "Cannot add a real account to a demo workspace or a demo account to a real workspace."
            )
        raise ResourceNotFoundError(
            "No UPkeep account found for that email. Ask the user to sign in with Google first "
            "or share a team join code."
        )

    valid_team_ids = _validate_org_teams(session, organization_id=organization_id, team_ids=team_ids)

    existing_org_mem = session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user.id,
        )
    )
    if existing_org_mem is not None:
        raise DuplicateMembershipError(
            "This user is already a member of this organization. "
            "Use the membership controls below to update their role or teams."
        )

    org_mem = OrganizationMembership(
        organization_id=organization_id,
        user_id=user.id,
        role=role,
    )
    session.add(org_mem)
    session.flush()
    for tid in valid_team_ids:
        session.add(
            TeamMembership(
                organization_id=organization_id,
                team_id=tid,
                user_id=user.id,
                role=role,
            )
        )
    session.commit()
    session.refresh(org_mem)

    return MemberResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=org_mem.role,  # type: ignore[arg-type]
        team_ids=valid_team_ids,
        created_at=org_mem.created_at,
    )


def update_org_member(
    session: Session,
    *,
    organization_id: uuid.UUID,
    target_user_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    role: Role | None = None,
    team_ids: list[uuid.UUID] | None = None,
) -> MemberResponse:
    """Promote/demote between member and manager or reassign teams (Admin-only).

    Never allows assigning 'admin', modifying an Admin, or demoting the last Admin.
    """
    if role is not None and role not in ("member", "manager"):
        raise MembershipValidationError("Only 'member' or 'manager' roles can be updated here.")

    row_pair = session.execute(
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == target_user_id,
        )
        .with_for_update()
    ).first()
    if row_pair is None:
        raise ResourceNotFoundError("Member not found in this organization.")
    org_mem, user = row_pair

    if org_mem.role == "admin":
        if target_user_id == actor_user_id or role is not None:
            raise MembershipValidationError("Organization Admin accounts cannot be demoted or modified here.")

    new_role: Role = role if role is not None else org_mem.role  # type: ignore[assignment]
    if role is not None:
        org_mem.role = new_role

    if team_ids is not None:
        if org_mem.role != "admin" and not team_ids:
            raise MembershipValidationError("A member or manager must belong to at least one team.")
        valid_team_ids = _validate_org_teams(
            session, organization_id=organization_id, team_ids=team_ids
        )
        existing_tms = session.scalars(
            select(TeamMembership).where(
                TeamMembership.organization_id == organization_id,
                TeamMembership.user_id == target_user_id,
            )
        ).all()
        valid_set = set(valid_team_ids)
        kept_ids: set[uuid.UUID] = set()
        for tm in existing_tms:
            if tm.team_id not in valid_set:
                session.delete(tm)
            else:
                tm.role = new_role
                kept_ids.add(tm.team_id)
        for tid in valid_team_ids:
            if tid not in kept_ids:
                session.add(
                    TeamMembership(
                        organization_id=organization_id,
                        team_id=tid,
                        user_id=target_user_id,
                        role=new_role,
                    )
                )
    elif role is not None:
        existing_tms = session.scalars(
            select(TeamMembership).where(
                TeamMembership.organization_id == organization_id,
                TeamMembership.user_id == target_user_id,
            )
        ).all()
        for tm in existing_tms:
            tm.role = new_role

    session.commit()
    session.refresh(org_mem)

    all_team_ids = list(
        session.scalars(
            select(TeamMembership.team_id).where(
                TeamMembership.organization_id == organization_id,
                TeamMembership.user_id == target_user_id,
            )
        ).all()
    )
    return MemberResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=org_mem.role,  # type: ignore[arg-type]
        team_ids=all_team_ids,
        created_at=org_mem.created_at,
    )


def remove_org_member(
    session: Session,
    *,
    organization_id: uuid.UUID,
    target_user_id: uuid.UUID,
) -> None:
    """Remove a non-Admin membership from an organization without deleting user or history.

    Clears active_organization_id/active_team_id on the removed user's sessions pointing
    to this organization so access ceases immediately.
    """
    org_mem = session.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == target_user_id,
        )
        .with_for_update()
    )
    if org_mem is None:
        raise ResourceNotFoundError("Member not found in this organization.")

    if org_mem.role == "admin":
        admin_count = session.scalar(
            select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.role == "admin",
            )
        ) or 0
        if admin_count <= 1:
            raise MembershipValidationError("Cannot remove the last organization Admin.")
        raise MembershipValidationError("Organization Admin accounts cannot be removed here.")

    org = session.get(Organization, organization_id)
    if org is not None and org.is_demo:
        target_user = session.get(User, target_user_id)
        from app.services.demo_auth_service import PRIMARY_DEMO_EMAILS

        if target_user is not None and target_user.email.lower() in PRIMARY_DEMO_EMAILS:
            raise MembershipValidationError(
                "Primary assessor demo accounts cannot be removed from the demo organization."
            )

    team_mems = session.scalars(
        select(TeamMembership).where(
            TeamMembership.organization_id == organization_id,
            TeamMembership.user_id == target_user_id,
        )
    ).all()
    for tm in team_mems:
        session.delete(tm)
    session.flush()
    session.delete(org_mem)

    stale_sessions = session.scalars(
        select(UserSession).where(
            UserSession.user_id == target_user_id,
            UserSession.active_organization_id == organization_id,
        )
    ).all()
    for s in stale_sessions:
        s.active_organization_id = None
        s.active_team_id = None

    session.commit()


def assign_org_member(
    session: Session,
    *,
    organization_id: uuid.UUID,
    email: str,
    role: Role,
    team_ids: list[uuid.UUID],
) -> MemberResponse:
    """Local CLI helper (cli_assessor.py) for attaching/updating any role explicitly."""
    clean_email = email.strip().lower()
    user = session.scalar(select(User).where(func.lower(User.email) == clean_email))
    if user is None:
        raise ResourceNotFoundError(
            "No UPkeep user found with that email. Ask them to sign in once with Google first."
        )

    valid_team_ids = _validate_org_teams(session, organization_id=organization_id, team_ids=team_ids)

    org_mem = session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user.id,
        )
    )
    if org_mem is None:
        org_mem = OrganizationMembership(
            organization_id=organization_id,
            user_id=user.id,
            role=role,
        )
        session.add(org_mem)
        session.flush()
    else:
        org_mem.role = role

    if valid_team_ids:
        existing_tms = session.scalars(
            select(TeamMembership).where(
                TeamMembership.organization_id == organization_id,
                TeamMembership.user_id == user.id,
            )
        ).all()
        existing_by_team = {tm.team_id: tm for tm in existing_tms}
        for tid in valid_team_ids:
            if tid in existing_by_team:
                existing_by_team[tid].role = role
            else:
                session.add(
                    TeamMembership(
                        organization_id=organization_id,
                        team_id=tid,
                        user_id=user.id,
                        role=role,
                    )
                )

    session.commit()
    session.refresh(org_mem)

    all_team_ids = list(
        session.scalars(
            select(TeamMembership.team_id).where(
                TeamMembership.organization_id == organization_id,
                TeamMembership.user_id == user.id,
            )
        ).all()
    )
    return MemberResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=org_mem.role,  # type: ignore[arg-type]
        team_ids=all_team_ids,
        created_at=org_mem.created_at,
    )


def update_org_settings(
    session: Session,
    *,
    organization_id: uuid.UUID,
    scan_interval_hours: int,
) -> Organization:
    org = session.get(Organization, organization_id)
    if org is None:
        raise ResourceNotFoundError("Organization not found.")
    org.scan_interval_hours = scan_interval_hours
    session.commit()
    session.refresh(org)
    return org
