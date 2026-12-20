import base64
import hashlib
import logging
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging_config import log_event
from app.models import (
    JoinCodeAttempt,
    Organization,
    OrganizationJoinCode,
    OrganizationMembership,
    Team,
    TeamMembership,
    User,
    UserSession,
)
from app.schemas.auth import (
    ActiveWorkspaceResponse,
    JoinCodeCreatedResponse,
    JoinCodeResponse,
    JoinCodeStatus,
    RedeemJoinCodeResponse,
)

logger = logging.getLogger(__name__)

# Base32 (RFC 4648 A-Z2-7) encoding of 16 cryptographically random bytes = 128 bits entropy.
JOIN_CODE_BYTES = 16
JOIN_CODE_PREFIX = "UPK"
BASE32_RE = re.compile(r"^[A-Z2-7]{26}$")

# DB-backed abuse prevention (multi-replica safe, zero Redis needed).
MAX_INVALID_ATTEMPTS = 10
ATTEMPT_WINDOW_MINUTES = 15


class JoinCodeNotFoundError(Exception):
    """Raised when a join code does not exist in the target organization."""


class JoinCodeValidationError(Exception):
    """Raised when join-code creation parameters reference an invalid team."""


class InvalidJoinCodeError(Exception):
    """Generic safe error for invalid, expired, revoked, or exhausted join codes."""


class JoinCodeRateLimitedError(Exception):
    """Raised when a user exceeds invalid join-code attempts within the window."""


class JoinCodeConflictError(Exception):
    """Raised when redemption is ambiguous for an existing elevated org member."""


def generate_plaintext_join_code() -> str:
    """Generate a 128-bit CSPRNG team join code formatted for manual sharing."""
    raw = secrets.token_bytes(JOIN_CODE_BYTES)
    encoded = base64.b32encode(raw).decode("ascii").rstrip("=")
    groups = [encoded[i : i + 5] for i in range(0, 20, 5)] + [encoded[20:]]
    return f"{JOIN_CODE_PREFIX}-{'-'.join(groups)}"


def normalize_join_code(raw_code: str) -> str | None:
    """Normalize user input without logging or echoing it back."""
    cleaned = re.sub(r"[\s-]+", "", raw_code.strip().upper())
    if cleaned.startswith(JOIN_CODE_PREFIX) and len(cleaned) == 26 + len(JOIN_CODE_PREFIX):
        cleaned = cleaned[len(JOIN_CODE_PREFIX) :]
    if not BASE32_RE.match(cleaned):
        return None
    return f"{JOIN_CODE_PREFIX}{cleaned}"


def hash_join_code(normalized_code: str) -> str:
    return hashlib.sha256(normalized_code.encode("utf-8")).hexdigest()


def _compute_status(row: OrganizationJoinCode, *, now: datetime) -> JoinCodeStatus:
    if row.revoked_at is not None:
        return "revoked"
    if row.expires_at <= now:
        return "expired"
    if row.redemption_count >= row.max_redemptions:
        return "exhausted"
    return "active"


def _to_response(
    row: OrganizationJoinCode,
    *,
    team_name: str,
    now: datetime | None = None,
) -> JoinCodeResponse:
    ts = now if now is not None else datetime.now(UTC)
    return JoinCodeResponse(
        id=row.id,
        organization_id=row.organization_id,
        team_id=row.team_id,
        team_name=team_name,
        created_by_user_id=row.created_by_user_id,
        created_at=row.created_at,
        expires_at=row.expires_at,
        revoked_at=row.revoked_at,
        max_redemptions=row.max_redemptions,
        redemption_count=row.redemption_count,
        status=_compute_status(row, now=ts),
    )


def create_join_code(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    created_by_user_id: uuid.UUID,
    expires_in_hours: int = 168,
    max_redemptions: int = 20,
) -> JoinCodeCreatedResponse:
    """Create a new hashed team join code; plaintext is returned exactly once."""
    team = session.scalar(
        select(Team).where(Team.id == team_id, Team.organization_id == organization_id)
    )
    if team is None:
        raise JoinCodeValidationError("Selected team does not belong to this organization.")

    plaintext = generate_plaintext_join_code()
    normalized = normalize_join_code(plaintext)
    assert normalized is not None
    now = datetime.now(UTC)
    expires_at = now + timedelta(hours=expires_in_hours)

    row = OrganizationJoinCode(
        organization_id=organization_id,
        team_id=team.id,
        code_hash=hash_join_code(normalized),
        created_by_user_id=created_by_user_id,
        created_at=now,
        expires_at=expires_at,
        max_redemptions=max_redemptions,
        redemption_count=0,
    )
    session.add(row)
    session.commit()
    session.refresh(row)

    log_event(
        logger,
        logging.INFO,
        "join_code.created",
        "Team join code generated",
        org_id=str(organization_id),
        team_id=str(team.id),
        code_id=str(row.id),
        actor_user_id=str(created_by_user_id),
    )
    base = _to_response(row, team_name=team.name, now=now)
    return JoinCodeCreatedResponse(**base.model_dump(), code=plaintext)


def list_join_codes(session: Session, *, organization_id: uuid.UUID) -> list[JoinCodeResponse]:
    """List metadata for all join codes in an organization (never returns plaintext)."""
    now = datetime.now(UTC)
    rows = session.execute(
        select(OrganizationJoinCode, Team.name)
        .join(Team, Team.id == OrganizationJoinCode.team_id)
        .where(OrganizationJoinCode.organization_id == organization_id)
        .order_by(OrganizationJoinCode.created_at.desc())
    ).all()
    return [_to_response(row, team_name=team_name, now=now) for row, team_name in rows]


def revoke_join_code(
    session: Session,
    *,
    organization_id: uuid.UUID,
    code_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> JoinCodeResponse:
    row_pair = session.execute(
        select(OrganizationJoinCode, Team.name)
        .join(Team, Team.id == OrganizationJoinCode.team_id)
        .where(
            OrganizationJoinCode.id == code_id,
            OrganizationJoinCode.organization_id == organization_id,
        )
    ).first()
    if row_pair is None:
        raise JoinCodeNotFoundError("Join code not found.")
    row, team_name = row_pair
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        session.commit()
        session.refresh(row)
        log_event(
            logger,
            logging.INFO,
            "join_code.revoked",
            "Team join code revoked",
            org_id=str(organization_id),
            team_id=str(row.team_id),
            code_id=str(row.id),
            actor_user_id=str(actor_user_id),
        )
    return _to_response(row, team_name=team_name)


def replace_join_code(
    session: Session,
    *,
    organization_id: uuid.UUID,
    code_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> JoinCodeCreatedResponse:
    """Atomically revoke an existing code and issue a replacement for the same team."""
    existing = session.scalar(
        select(OrganizationJoinCode).where(
            OrganizationJoinCode.id == code_id,
            OrganizationJoinCode.organization_id == organization_id,
        )
    )
    if existing is None:
        raise JoinCodeNotFoundError("Join code not found.")
    team = session.get(Team, existing.team_id)
    assert team is not None

    now = datetime.now(UTC)
    if existing.revoked_at is None:
        existing.revoked_at = now

    original_duration = existing.expires_at - existing.created_at
    expires_at = now + (original_duration if original_duration.total_seconds() >= 3600 else timedelta(hours=168))

    plaintext = generate_plaintext_join_code()
    normalized = normalize_join_code(plaintext)
    assert normalized is not None

    new_row = OrganizationJoinCode(
        organization_id=organization_id,
        team_id=existing.team_id,
        code_hash=hash_join_code(normalized),
        created_by_user_id=actor_user_id,
        created_at=now,
        expires_at=expires_at,
        max_redemptions=existing.max_redemptions,
        redemption_count=0,
    )
    session.add(new_row)
    session.commit()
    session.refresh(new_row)

    log_event(
        logger,
        logging.INFO,
        "join_code.replaced",
        "Team join code replaced",
        org_id=str(organization_id),
        team_id=str(existing.team_id),
        old_code_id=str(existing.id),
        new_code_id=str(new_row.id),
        actor_user_id=str(actor_user_id),
    )
    base = _to_response(new_row, team_name=team.name, now=now)
    return JoinCodeCreatedResponse(**base.model_dump(), code=plaintext)


def _check_and_record_attempt(session: Session, *, user_id: uuid.UUID, record_failure: bool) -> None:
    now = datetime.now(UTC)
    window_start = now - timedelta(minutes=ATTEMPT_WINDOW_MINUTES)
    recent_failures = session.scalar(
        select(func.count(JoinCodeAttempt.id)).where(
            JoinCodeAttempt.user_id == user_id,
            JoinCodeAttempt.attempted_at >= window_start,
        )
    ) or 0
    if recent_failures >= MAX_INVALID_ATTEMPTS and not record_failure:
        raise JoinCodeRateLimitedError(
            "Too many invalid join-code attempts. Please wait 15 minutes and try again."
        )
    if record_failure:
        session.add(JoinCodeAttempt(user_id=user_id, attempted_at=now))
        session.commit()


def redeem_join_code(
    session: Session,
    *,
    user: User,
    user_session: UserSession,
    raw_code: str,
) -> RedeemJoinCodeResponse:
    """Concurrency-safe join-code redemption granting Member access only.

    Uses SELECT ... FOR UPDATE on the join-code row so parallel redemptions
    cannot exceed max_redemptions. Never logs the submitted plaintext code.
    """
    _check_and_record_attempt(session, user_id=user.id, record_failure=False)

    normalized = normalize_join_code(raw_code)
    if normalized is None:
        _check_and_record_attempt(session, user_id=user.id, record_failure=True)
        log_event(
            logger,
            logging.WARNING,
            "join_code.redeem_failed",
            "Join code failed format validation",
            user_id=str(user.id),
        )
        raise InvalidJoinCodeError("Invalid, expired, revoked, or exhausted join code.")

    code_hash = hash_join_code(normalized)
    now = datetime.now(UTC)

    row = session.scalar(
        select(OrganizationJoinCode)
        .where(OrganizationJoinCode.code_hash == code_hash)
        .with_for_update()
    )
    if (
        row is None
        or row.revoked_at is not None
        or row.expires_at <= now
    ):
        _check_and_record_attempt(session, user_id=user.id, record_failure=True)
        log_event(
            logger,
            logging.WARNING,
            "join_code.redeem_failed",
            "Join code invalid, expired, or revoked",
            user_id=str(user.id),
        )
        raise InvalidJoinCodeError("Invalid, expired, revoked, or exhausted join code.")

    org = session.get(Organization, row.organization_id)
    team = session.scalar(
        select(Team).where(Team.id == row.team_id, Team.organization_id == row.organization_id)
    )
    if org is None or team is None:
        session.rollback()
        raise InvalidJoinCodeError("Invalid, expired, revoked, or exhausted join code.")

    # Strict sandbox boundary: demo users cannot join real orgs, real users cannot join demo org.
    if (user.auth_provider == "demo") != bool(org.is_demo):
        _check_and_record_attempt(session, user_id=user.id, record_failure=True)
        log_event(
            logger,
            logging.WARNING,
            "join_code.sandbox_mismatch",
            "Blocked cross-sandbox join code redemption",
            user_id=str(user.id),
        )
        raise InvalidJoinCodeError("Invalid, expired, revoked, or exhausted join code.")

    org_mem = session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org.id,
            OrganizationMembership.user_id == user.id,
        )
    )
    team_mem = session.scalar(
        select(TeamMembership).where(
            TeamMembership.organization_id == org.id,
            TeamMembership.team_id == team.id,
            TeamMembership.user_id == user.id,
        )
    )

    # Preserve existing elevated roles without silent demotion or unintended privilege spread.
    if org_mem is not None and org_mem.role in ("admin", "manager"):
        if org_mem.role == "admin" or team_mem is not None:
            user_session.active_organization_id = org.id
            user_session.active_team_id = team.id
            session.commit()
            return RedeemJoinCodeResponse(
                workspace=ActiveWorkspaceResponse(
                    organization_id=org.id,
                    organization_name=org.name,
                    organization_slug=org.slug,
                    team_id=team.id,
                    team_name=team.name,
                    team_slug=team.slug,
                    role=org_mem.role,  # type: ignore[arg-type]
                    scan_interval_hours=org.scan_interval_hours,
                ),
                already_member=True,
            )
        session.rollback()
        raise JoinCodeConflictError(
            "You already hold Manager access in this organization. "
            "Ask an organization Admin to assign additional teams explicitly."
        )

    # Idempotent redemption for an existing Member of the same team (no extra slot consumed).
    if org_mem is not None and team_mem is not None:
        user_session.active_organization_id = org.id
        user_session.active_team_id = team.id
        session.commit()
        return RedeemJoinCodeResponse(
            workspace=ActiveWorkspaceResponse(
                organization_id=org.id,
                organization_name=org.name,
                organization_slug=org.slug,
                team_id=team.id,
                team_name=team.name,
                team_slug=team.slug,
                role="member",
                scan_interval_hours=org.scan_interval_hours,
            ),
            already_member=True,
        )

    if row.redemption_count >= row.max_redemptions:
        _check_and_record_attempt(session, user_id=user.id, record_failure=True)
        log_event(
            logger,
            logging.WARNING,
            "join_code.exhausted",
            "Join code redemption limit reached",
            user_id=str(user.id),
            code_id=str(row.id),
        )
        raise InvalidJoinCodeError("Invalid, expired, revoked, or exhausted join code.")

    if org_mem is None:
        org_mem = OrganizationMembership(
            organization_id=org.id,
            user_id=user.id,
            role="member",
        )
        session.add(org_mem)
        session.flush()

    session.add(
        TeamMembership(
            organization_id=org.id,
            team_id=team.id,
            user_id=user.id,
            role="member",
        )
    )
    row.redemption_count += 1
    user_session.active_organization_id = org.id
    user_session.active_team_id = team.id
    session.commit()

    log_event(
        logger,
        logging.INFO,
        "join_code.redeemed",
        "User joined team via join code",
        user_id=str(user.id),
        org_id=str(org.id),
        team_id=str(team.id),
        code_id=str(row.id),
    )
    return RedeemJoinCodeResponse(
        workspace=ActiveWorkspaceResponse(
            organization_id=org.id,
            organization_name=org.name,
            organization_slug=org.slug,
            team_id=team.id,
            team_name=team.name,
            team_slug=team.slug,
            role="member",
            scan_interval_hours=org.scan_interval_hours,
        ),
        already_member=False,
    )
