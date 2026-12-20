import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import log_event
from app.models import (
    DemoCredential,
    DemoLoginAttempt,
    Dependency,
    Organization,
    OrganizationMembership,
    ScanRun,
    User,
)

logger = logging.getLogger(__name__)

DEMO_ORG_NAME = "UPkeep Demo Engineering"
DEMO_ORG_SLUG = "upkeep-demo-engineering"
DEMO_BACKEND_TEAM = ("Backend Engineering", "backend-engineering")
DEMO_AI_TEAM = ("AI Engineering", "ai-engineering")

DEMO_ACCOUNTS: tuple[dict[str, str], ...] = (
    {"display_name": "Demo Admin", "email": "admin@upkeep.demo", "role": "admin", "team_slug": "all"},
    {"display_name": "Demo Manager", "email": "manager@upkeep.demo", "role": "manager", "team_slug": "backend-engineering"},
    {"display_name": "Demo Member 1", "email": "member1@upkeep.demo", "role": "member", "team_slug": "backend-engineering"},
    {"display_name": "Demo Member 2", "email": "member2@upkeep.demo", "role": "member", "team_slug": "backend-engineering"},
    {"display_name": "Demo Member 3", "email": "member3@upkeep.demo", "role": "member", "team_slug": "backend-engineering"},
    {"display_name": "Demo Member 4", "email": "member4@upkeep.demo", "role": "member", "team_slug": "ai-engineering"},
    {"display_name": "Demo Member 5", "email": "member5@upkeep.demo", "role": "member", "team_slug": "ai-engineering"},
)

PRIMARY_DEMO_EMAILS = frozenset(acc["email"] for acc in DEMO_ACCOUNTS)

WEAK_DEMO_PASSWORDS = frozenset(
    {
        "admin",
        "manager",
        "member",
        "member1",
        "member2",
        "member3",
        "member4",
        "member5",
        "password",
        "changeme",
        "123456",
        "12345678",
        "demo",
        "upkeep",
    }
)

_PASSWORD_HASHER = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)
# Precomputed dummy Argon2id hash to equalize verification time for unknown accounts.
_DUMMY_HASH = _PASSWORD_HASHER.hash(secrets.token_urlsafe(24))


class DemoLoginDisabledError(Exception):
    """Raised when demo authentication is disabled by configuration."""


class DemoAuthenticationError(Exception):
    """Generic safe error for invalid, expired, or inactive demo credentials."""


class DemoRateLimitedError(Exception):
    """Raised when demo login attempts exceed configured DB-backed limits."""


class DemoScanRateLimitedError(Exception):
    """Raised when demo organization scan rate limit is exceeded."""


def hash_identifier(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_password(plaintext: str) -> str:
    return _PASSWORD_HASHER.hash(plaintext)


def verify_password(stored_hash: str, plaintext: str) -> bool:
    try:
        return bool(_PASSWORD_HASHER.verify(stored_hash, plaintext))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def is_weak_password(password: str) -> bool:
    return password.strip().lower() in WEAK_DEMO_PASSWORDS or len(password) < 12


def is_demo_session_still_valid(session: Session, user: User) -> bool:
    """Enforce live demo-enabled, active, and non-expired checks on existing sessions."""
    if user.auth_provider != "demo":
        return True
    if not settings.DEMO_LOGIN_ENABLED:
        return False
    cred = session.get(DemoCredential, user.id)
    if cred is None or not cred.is_active:
        return False
    if cred.expires_at is not None and cred.expires_at <= datetime.now(UTC):
        return False
    return True


def _reserve_login_attempt(
    session: Session,
    *,
    email_hash: str,
    source_key: str,
) -> uuid.UUID:
    """Atomically enforce rate limits and reserve an attempt slot before Argon2id hashing.

    On successful login the reserved row is deleted, so valid users never consume slots,
    while concurrent brute-force requests can never bypass the limit.
    """
    window_start = datetime.now(UTC) - timedelta(minutes=settings.DEMO_LOGIN_WINDOW_MINUTES)
    # Sort lock keys deterministically to prevent deadlocks across concurrent workers.
    for key in sorted((f"demo_email:{email_hash}", f"demo_src:{source_key}")):
        session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": key})

    email_attempts = session.scalar(
        select(func.count(DemoLoginAttempt.id)).where(
            DemoLoginAttempt.email_hash == email_hash,
            DemoLoginAttempt.attempted_at >= window_start,
        )
    ) or 0
    source_attempts = session.scalar(
        select(func.count(DemoLoginAttempt.id)).where(
            DemoLoginAttempt.source_key == source_key,
            DemoLoginAttempt.attempted_at >= window_start,
        )
    ) or 0

    if (
        email_attempts >= settings.DEMO_LOGIN_MAX_ATTEMPTS_PER_EMAIL
        or source_attempts >= settings.DEMO_LOGIN_MAX_ATTEMPTS_PER_SOURCE
    ):
        session.rollback()
        raise DemoRateLimitedError(
            f"Too many sign-in attempts. Please wait {settings.DEMO_LOGIN_WINDOW_MINUTES} minutes and try again."
        )

    attempt = DemoLoginAttempt(
        email_hash=email_hash,
        source_key=source_key,
        attempted_at=datetime.now(UTC),
    )
    session.add(attempt)
    session.commit()
    return attempt.id


def _clear_reserved_attempt(session: Session, attempt_id: uuid.UUID) -> None:
    session.execute(delete(DemoLoginAttempt).where(DemoLoginAttempt.id == attempt_id))
    session.commit()


def prune_old_demo_login_attempts(session: Session, *, retention_hours: int = 24) -> int:
    cutoff = datetime.now(UTC) - timedelta(hours=retention_hours)
    result = session.execute(
        delete(DemoLoginAttempt).where(DemoLoginAttempt.attempted_at < cutoff)
    )
    session.commit()
    return int(result.rowcount or 0)


def authenticate_demo_user(
    session: Session,
    *,
    email: str,
    password: str,
    source_ip: str,
) -> User:
    """Authenticate an explicitly provisioned demo identity using Argon2id.

    Releases the read transaction before running Argon2id verification so DB
    connections are never held during CPU-hard hashing.
    """
    if not settings.DEMO_LOGIN_ENABLED:
        raise DemoLoginDisabledError("Demo sign-in is disabled on this server.")

    clean_email = email.strip().lower()
    email_hash = hash_identifier(clean_email)
    source_key = hash_identifier(source_ip.strip() or "unknown")

    # Reserve rate-limit slot atomically and commit before reading user / hashing.
    attempt_id = _reserve_login_attempt(session, email_hash=email_hash, source_key=source_key)

    row_pair = session.execute(
        select(User, DemoCredential)
        .join(DemoCredential, DemoCredential.user_id == User.id)
        .where(
            User.auth_provider == "demo",
            func.lower(User.email) == clean_email,
        )
    ).first()

    has_demo_membership = False
    stored_hash = _DUMMY_HASH
    cred_active = False
    cred_expired = True
    user_id: uuid.UUID | None = None

    if row_pair is not None:
        user_obj, cred_obj = row_pair
        user_id = user_obj.id
        stored_hash = cred_obj.password_hash
        cred_active = bool(cred_obj.is_active)
        cred_expired = bool(
            cred_obj.expires_at is not None and cred_obj.expires_at <= datetime.now(UTC)
        )
        demo_org_count = session.scalar(
            select(func.count(OrganizationMembership.id))
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.user_id == user_obj.id,
                Organization.is_demo.is_(True),
            )
        ) or 0
        has_demo_membership = demo_org_count > 0

    # End read transaction before CPU-intensive Argon2id verification.
    session.rollback()

    password_ok = verify_password(stored_hash, password)
    if (
        user_id is None
        or not password_ok
        or not cred_active
        or cred_expired
        or not has_demo_membership
    ):
        log_event(
            logger,
            logging.WARNING,
            "auth.demo_login_failed",
            "Demo login rejected",
            email_hash_prefix=email_hash[:8],
        )
        raise DemoAuthenticationError("Invalid email or password.")

    _clear_reserved_attempt(session, attempt_id)
    user = session.get(User, user_id)
    if user is None:
        raise DemoAuthenticationError("Invalid email or password.")

    log_event(
        logger,
        logging.INFO,
        "auth.demo_login_succeeded",
        "User authenticated via demo credentials",
        user_id=str(user.id),
    )
    return user


def check_demo_scan_limit(session: Session, *, organization: Organization) -> None:
    """Bound scan volume inside the shared demo sandbox to protect external API quotas."""
    if not organization.is_demo:
        return
    window_start = datetime.now(UTC) - timedelta(minutes=settings.DEMO_SCAN_WINDOW_MINUTES)
    recent_scans = session.scalar(
        select(func.count(ScanRun.id))
        .join(Dependency, Dependency.id == ScanRun.dependency_id)
        .where(
            Dependency.organization_id == organization.id,
            ScanRun.started_at >= window_start,
        )
    ) or 0
    if recent_scans >= settings.DEMO_SCAN_MAX_PER_WINDOW:
        raise DemoScanRateLimitedError(
            f"Demo workspace scan limit reached ({settings.DEMO_SCAN_MAX_PER_WINDOW} scans per "
            f"{settings.DEMO_SCAN_WINDOW_MINUTES} minutes). Please wait before triggering another scan."
        )
