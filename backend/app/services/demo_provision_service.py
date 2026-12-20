from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    DemoCredential,
    Dependency,
    Organization,
    OrganizationMembership,
    ScanRun,
    Team,
    TeamMembership,
    User,
)
from app.services.demo_auth_service import (
    DEMO_ACCOUNTS,
    DEMO_AI_TEAM,
    DEMO_BACKEND_TEAM,
    DEMO_ORG_NAME,
    DEMO_ORG_SLUG,
    hash_password,
    is_weak_password,
)
from app.services.dependency_service import DuplicateDependencyError, register_dependency
from app.services.scan_service import ScanAlreadyInProgressError, execute_dependency_scan

DEMO_DEPENDENCIES: dict[str, tuple[tuple[str, str], ...]] = {
    "backend-engineering": (
        ("requests", "2.19.0"),
        ("fastapi", "0.115.0"),
        ("httpx", "0.28.1"),
    ),
    "ai-engineering": (
        ("numpy", "1.24.0"),
        ("pandas", "2.0.0"),
        ("pillow", "9.0.0"),
    ),
}

DEMO_PASSWORD_ENV_KEYS: dict[str, str] = {
    "admin@upkeep.demo": "DEMO_ADMIN_PASSWORD",
    "manager@upkeep.demo": "DEMO_MANAGER_PASSWORD",
    "member1@upkeep.demo": "DEMO_MEMBER1_PASSWORD",
    "member2@upkeep.demo": "DEMO_MEMBER2_PASSWORD",
    "member3@upkeep.demo": "DEMO_MEMBER3_PASSWORD",
    "member4@upkeep.demo": "DEMO_MEMBER4_PASSWORD",
    "member5@upkeep.demo": "DEMO_MEMBER5_PASSWORD",
}


class DemoCollisionError(Exception):
    """Raised when demo provisioning collides with a non-demo org or Google identity."""


class DemoPasswordPolicyError(ValueError):
    """Raised when a weak/short password is supplied for production demo provisioning."""


def _validate_passwords_for_env(passwords: dict[str, str], *, strict: bool) -> None:
    for email, pw in passwords.items():
        if not pw:
            raise DemoPasswordPolicyError(f"Password for {email} cannot be empty.")
        if strict and is_weak_password(pw):
            raise DemoPasswordPolicyError(
                f"Password for {email} rejected: production demo passwords must be at least "
                "12 characters and cannot match weak local testing passwords."
            )


def _get_or_create_demo_org_and_teams(session: Session) -> tuple[Organization, dict[str, Team]]:
    org = session.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    if org is not None and not org.is_demo:
        raise DemoCollisionError(
            f"Organization '{DEMO_ORG_SLUG}' already exists and is not marked as a demo sandbox."
        )
    if org is None:
        org = Organization(
            name=DEMO_ORG_NAME,
            slug=DEMO_ORG_SLUG,
            scan_interval_hours=settings.DEFAULT_SCAN_INTERVAL_HOURS,
            is_demo=True,
        )
        session.add(org)
        session.flush()

    teams_by_slug: dict[str, Team] = {}
    for team_name, team_slug in (DEMO_BACKEND_TEAM, DEMO_AI_TEAM):
        team = session.scalar(
            select(Team).where(Team.organization_id == org.id, Team.slug == team_slug)
        )
        if team is None:
            team = Team(organization_id=org.id, name=team_name, slug=team_slug)
            session.add(team)
            session.flush()
        teams_by_slug[team_slug] = team
    return org, teams_by_slug


def provision_demo_environment(
    session: Session,
    *,
    passwords: dict[str, str],
    expires_days: int | None = None,
    strict_password_policy: bool | None = None,
    run_scans: bool = False,
) -> dict[str, Any]:
    """Idempotently provision UPkeep Demo Engineering, 2 teams, 7 accounts, and 6 deps.

    Never overwrites existing passwords, never touches real-user data, and fails safely
    on any org/identity collision.
    """
    is_strict = (
        strict_password_policy
        if strict_password_policy is not None
        else settings.APP_ENV.strip().lower() not in {"development", "test"}
    )
    _validate_passwords_for_env(passwords, strict=is_strict)

    expiry_days = expires_days if expires_days is not None else settings.DEMO_DEFAULT_EXPIRY_DAYS
    expires_at = datetime.now(UTC) + timedelta(days=expiry_days)

    org, teams_by_slug = _get_or_create_demo_org_and_teams(session)

    users_created = 0
    users_existing = 0
    memberships_created = 0

    for acc in DEMO_ACCOUNTS:
        email = acc["email"].lower()
        existing_collision = session.scalar(
            select(User).where(
                func.lower(User.email) == email,
                User.auth_provider != "demo",
            )
        )
        if existing_collision is not None:
            session.rollback()
            raise DemoCollisionError(
                f"Email '{email}' is already registered under a non-demo identity provider."
            )

        user = session.scalar(
            select(User).where(
                User.auth_provider == "demo",
                User.external_subject == email,
            )
        )
        if user is None:
            if email not in passwords:
                session.rollback()
                raise DemoPasswordPolicyError(
                    f"Missing password for new demo account '{email}' "
                    f"(expected env {DEMO_PASSWORD_ENV_KEYS[email]})."
                )
            user = User(
                auth_provider="demo",
                external_subject=email,
                email=email,
                email_verified=False,
                display_name=acc["display_name"],
                picture_url=None,
            )
            session.add(user)
            session.flush()
            session.add(
                DemoCredential(
                    user_id=user.id,
                    password_hash=hash_password(passwords[email]),
                    is_active=True,
                    expires_at=expires_at,
                )
            )
            users_created += 1
        else:
            users_existing += 1
            cred = session.get(DemoCredential, user.id)
            if cred is None:
                if email not in passwords:
                    session.rollback()
                    raise DemoPasswordPolicyError(f"Missing password for demo account '{email}'.")
                session.add(
                    DemoCredential(
                        user_id=user.id,
                        password_hash=hash_password(passwords[email]),
                        is_active=True,
                        expires_at=expires_at,
                    )
                )

        # Ensure organization membership exists (do not overwrite existing roles).
        org_mem = session.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.user_id == user.id,
            )
        )
        if org_mem is None:
            session.add(
                OrganizationMembership(
                    organization_id=org.id,
                    user_id=user.id,
                    role=acc["role"],
                )
            )
            session.flush()
            memberships_created += 1

        target_teams = (
            list(teams_by_slug.values())
            if acc["team_slug"] == "all"
            else [teams_by_slug[acc["team_slug"]]]
        )
        for team in target_teams:
            tm = session.scalar(
                select(TeamMembership).where(
                    TeamMembership.organization_id == org.id,
                    TeamMembership.team_id == team.id,
                    TeamMembership.user_id == user.id,
                )
            )
            if tm is None:
                session.add(
                    TeamMembership(
                        organization_id=org.id,
                        team_id=team.id,
                        user_id=user.id,
                        role=acc["role"],
                    )
                )
                session.flush()
                memberships_created += 1

    session.commit()

    deps_created = 0
    deps_existing = 0
    registered_deps: list[Dependency] = []
    for team_slug, dep_pairs in DEMO_DEPENDENCIES.items():
        team = teams_by_slug[team_slug]
        for pkg_name, version in dep_pairs:
            try:
                dep = register_dependency(
                    session,
                    organization_id=org.id,
                    team_id=team.id,
                    package_name=pkg_name,
                    installed_version=version,
                )
                deps_created += 1
                registered_deps.append(dep)
            except DuplicateDependencyError:
                deps_existing += 1
                existing_dep = session.scalar(
                    select(Dependency).where(
                        Dependency.organization_id == org.id,
                        Dependency.team_id == team.id,
                        Dependency.normalized_package_name == pkg_name.lower(),
                    )
                )
                if existing_dep is not None:
                    registered_deps.append(existing_dep)

    scan_summary: dict[str, int] | None = None
    if run_scans:
        scan_summary = {"completed": 0, "partial": 0, "failed": 0, "skipped": 0}
        for dep in registered_deps:
            try:
                res = execute_dependency_scan(dependency=dep)
                scan_summary[res.status] = scan_summary.get(res.status, 0) + 1
            except ScanAlreadyInProgressError:
                scan_summary["skipped"] += 1
            except Exception:
                scan_summary["failed"] += 1

    return {
        "organization": org.name,
        "organization_slug": org.slug,
        "teams": sorted(teams_by_slug.keys()),
        "users_created": users_created,
        "users_existing": users_existing,
        "memberships_created": memberships_created,
        "dependencies_created": deps_created,
        "dependencies_existing": deps_existing,
        "scan_summary": scan_summary,
    }


def rotate_demo_passwords(
    session: Session,
    *,
    passwords: dict[str, str],
    expires_days: int | None = None,
    strict_password_policy: bool | None = None,
) -> dict[str, Any]:
    is_strict = (
        strict_password_policy
        if strict_password_policy is not None
        else settings.APP_ENV.strip().lower() not in {"development", "test"}
    )
    _validate_passwords_for_env(passwords, strict=is_strict)

    updated = 0
    new_expiry = (
        datetime.now(UTC) + timedelta(days=expires_days)
        if expires_days is not None
        else None
    )
    for email, pw in passwords.items():
        clean_email = email.strip().lower()
        user = session.scalar(
            select(User).where(
                User.auth_provider == "demo",
                func.lower(User.email) == clean_email,
            )
        )
        if user is None:
            continue
        cred = session.get(DemoCredential, user.id)
        if cred is None:
            continue
        cred.password_hash = hash_password(pw)
        cred.is_active = True
        if new_expiry is not None:
            cred.expires_at = new_expiry
        updated += 1
    session.commit()
    return {"rotated_accounts": updated}


def set_demo_accounts_active(
    session: Session,
    *,
    active: bool,
    expires_days: int | None = None,
) -> dict[str, Any]:
    rows = session.execute(
        select(DemoCredential)
        .join(User, User.id == DemoCredential.user_id)
        .where(User.auth_provider == "demo")
    ).scalars().all()
    new_expiry = (
        datetime.now(UTC) + timedelta(days=expires_days)
        if expires_days is not None
        else None
    )
    for cred in rows:
        cred.is_active = active
        if active and new_expiry is not None:
            cred.expires_at = new_expiry
    session.commit()
    return {"updated_accounts": len(rows), "is_active": active}


def get_demo_status(session: Session) -> dict[str, Any]:
    """Safe status report — never outputs passwords or password hashes."""
    org = session.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    if org is None:
        return {"provisioned": False, "demo_login_enabled": settings.DEMO_LOGIN_ENABLED}

    teams = list(session.scalars(select(Team).where(Team.organization_id == org.id)).all())
    user_rows = session.execute(
        select(User, DemoCredential, OrganizationMembership)
        .join(DemoCredential, DemoCredential.user_id == User.id)
        .join(
            OrganizationMembership,
            (OrganizationMembership.user_id == User.id)
            & (OrganizationMembership.organization_id == org.id),
        )
        .order_by(User.email.asc())
    ).all()
    dep_count = session.scalar(
        select(func.count(Dependency.id)).where(Dependency.organization_id == org.id)
    ) or 0
    scan_count = session.scalar(
        select(func.count(ScanRun.id))
        .join(Dependency, Dependency.id == ScanRun.dependency_id)
        .where(Dependency.organization_id == org.id)
    ) or 0
    now = datetime.now(UTC)
    return {
        "provisioned": True,
        "demo_login_enabled": settings.DEMO_LOGIN_ENABLED,
        "organization": org.name,
        "is_demo": org.is_demo,
        "teams": [t.name for t in teams],
        "dependency_count": dep_count,
        "scan_count": scan_count,
        "accounts": [
            {
                "email": u.email,
                "display_name": u.display_name,
                "role": om.role,
                "is_active": c.is_active,
                "expired": bool(c.expires_at is not None and c.expires_at <= now),
                "expires_at": c.expires_at.isoformat() if c.expires_at else None,
            }
            for u, c, om in user_rows
        ],
    }
