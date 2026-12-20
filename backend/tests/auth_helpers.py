"""Test-only helpers for creating authenticated PostgreSQL sessions and cleaning up."""

import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    Dependency,
    Organization,
    OrganizationMembership,
    PackageMetadata,
    RawApiResponse,
    RepositoryHealth,
    ScanRun,
    Team,
    TeamMembership,
    User,
    Vulnerability,
)
from app.services.auth_service import create_session


def create_test_user_with_session(
    session: Session,
    *,
    email: str | None = None,
    display_name: str = "Test User",
    org: Organization | None = None,
    team: Team | None = None,
    role: str = "admin",
) -> tuple[User, dict[str, str], dict[str, str]]:
    """Create a real DB user + optional org/team membership + opaque session.

    Returns (user, cookies_dict, csrf_headers_dict).
    """
    uid = uuid.uuid4().hex[:8]
    user = User(
        auth_provider="google",
        external_subject=f"sub-{uid}",
        email=email or f"user-{uid}@example.com",
        email_verified=True,
        display_name=display_name,
    )
    session.add(user)
    session.flush()

    if org is not None:
        session.add(OrganizationMembership(organization_id=org.id, user_id=user.id, role=role))
        session.flush()
    if org is not None and team is not None:
        session.add(
            TeamMembership(organization_id=org.id, team_id=team.id, user_id=user.id, role=role)
        )
        session.flush()

    session.commit()
    user_session, raw_token = create_session(session, user_id=user.id)
    cookies = {settings.SESSION_COOKIE_NAME: raw_token}
    headers = {"X-CSRF-Token": user_session.csrf_token}
    return user, cookies, headers


def cleanup_test_org_and_users(
    session: Session,
    *,
    org_ids: list[uuid.UUID],
    user_ids: list[uuid.UUID],
) -> None:
    """Clean up test records in child->parent order respecting ON DELETE RESTRICT."""
    if user_ids:
        session.execute(text("DELETE FROM sessions WHERE user_id = ANY(:ids)"), {"ids": user_ids})
        session.execute(
            text("DELETE FROM join_code_attempts WHERE user_id = ANY(:ids)"),
            {"ids": user_ids},
        )
    for org_id in org_ids:
        dep_ids = list(
            session.scalars(select(Dependency.id).where(Dependency.organization_id == org_id)).all()
        )
        if dep_ids:
            scan_ids = list(
                session.scalars(select(ScanRun.id).where(ScanRun.dependency_id.in_(dep_ids))).all()
            )
            if scan_ids:
                for model in (RawApiResponse, PackageMetadata, Vulnerability, RepositoryHealth):
                    session.execute(
                        text(f"DELETE FROM {model.__tablename__} WHERE scan_run_id = ANY(:ids)"),
                        {"ids": scan_ids},
                    )
                session.execute(text("DELETE FROM scan_runs WHERE id = ANY(:ids)"), {"ids": scan_ids})
            session.execute(text("DELETE FROM dependencies WHERE id = ANY(:ids)"), {"ids": dep_ids})
        session.execute(
            text("DELETE FROM organization_join_codes WHERE organization_id = :id"),
            {"id": org_id},
        )
        session.execute(text("DELETE FROM team_memberships WHERE organization_id = :id"), {"id": org_id})
        session.execute(
            text("DELETE FROM organization_memberships WHERE organization_id = :id"),
            {"id": org_id},
        )
        session.execute(text("DELETE FROM teams WHERE organization_id = :id"), {"id": org_id})
        session.execute(text("DELETE FROM organizations WHERE id = :id"), {"id": org_id})
    if user_ids:
        session.execute(text("DELETE FROM users WHERE id = ANY(:ids)"), {"ids": user_ids})
    session.commit()
