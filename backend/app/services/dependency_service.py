import re
import uuid

from packaging.utils import canonicalize_name, canonicalize_version
from packaging.version import InvalidVersion, Version
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Dependency, Organization, Team
from app.repositories import (
    count_dependencies_for_team,
    create_dependency,
    get_dependency_for_team,
    get_organization_by_slug,
    get_team_by_slug,
    list_dependencies_for_team,
)

# PEP 508 package identifier grammar (rejects whitespace, slashes, path traversal, symbols).
PEP508_PACKAGE_NAME_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$")
ALLOWED_DEV_WORKSPACE_ENVS = frozenset({"development", "test"})


class InvalidDependencyInputError(ValueError):
    """Raised when a package name or PEP 440 version fails validation."""


class DuplicateDependencyError(Exception):
    """Raised when the canonical dependency already exists within the owning team."""


class DependencyNotFoundError(Exception):
    """Raised when a dependency does not exist within the owning workspace."""


class DevWorkspaceDisabledError(Exception):
    """Raised when temporary dev-only dependency endpoints are accessed outside dev/test."""


class DevWorkspaceNotConfiguredError(Exception):
    """Raised when the configured dev organization/team has not been seeded."""


def normalize_package_name(raw_name: str) -> tuple[str, str]:
    """Validate and normalize a PyPI package name, returning (original, normalized)."""
    original = raw_name.strip()
    if not original or len(original) > 255:
        raise InvalidDependencyInputError("Package name must be between 1 and 255 characters.")
    if not PEP508_PACKAGE_NAME_RE.match(original):
        raise InvalidDependencyInputError(
            "Package name must contain only ASCII letters, digits, '.', '_', or '-', "
            "and start and end with a letter or digit."
        )
    return original, canonicalize_name(original)


def normalize_version(raw_version: str) -> tuple[str, str]:
    """Validate a PEP 440 version and return (original, canonical)."""
    original = raw_version.strip()
    if not original or len(original) > 128:
        raise InvalidDependencyInputError("Installed version must be between 1 and 128 characters.")
    try:
        parsed = Version(original)
    except InvalidVersion as exc:
        raise InvalidDependencyInputError(
            f"Installed version '{original}' is not a valid PEP 440 version."
        ) from exc
    return original, canonicalize_version(parsed, strip_trailing_zero=True)


def resolve_dev_workspace(session: Session) -> tuple[Organization, Team]:
    """Resolve the controlled V1 development/test workspace, failing closed otherwise.

    NOTE: Temporary development mechanism only — NOT production authentication or RBAC.
    """
    if settings.APP_ENV.strip().lower() not in ALLOWED_DEV_WORKSPACE_ENVS:
        raise DevWorkspaceDisabledError(
            "Development workspace dependency endpoints are disabled in this environment."
        )

    org = get_organization_by_slug(session, slug=settings.DEV_WORKSPACE_ORG_SLUG)
    if org is None:
        raise DevWorkspaceNotConfiguredError(
            "Configured development workspace organization is not initialized."
        )

    team = get_team_by_slug(
        session,
        organization_id=org.id,
        slug=settings.DEV_WORKSPACE_TEAM_SLUG,
    )
    if team is None:
        raise DevWorkspaceNotConfiguredError(
            "Configured development workspace team is not initialized."
        )

    return org, team


def register_dependency(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    package_name: str,
    installed_version: str,
    ecosystem: str = "PyPI",
) -> Dependency:
    """Validate, normalize, and persist a dependency relying on DB uniqueness for safety."""
    original_name, normalized_name = normalize_package_name(package_name)
    original_version, canonical_ver = normalize_version(installed_version)

    try:
        dependency = create_dependency(
            session,
            organization_id=organization_id,
            team_id=team_id,
            package_name=original_name,
            normalized_package_name=normalized_name,
            installed_version=original_version,
            canonical_version=canonical_ver,
            ecosystem=ecosystem,
        )
        session.commit()
        session.refresh(dependency)
        return dependency
    except IntegrityError as exc:
        session.rollback()
        constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint_name == "uq_dependencies_team_canonical_identity":
            raise DuplicateDependencyError(
                f"Dependency '{normalized_name}' (version '{canonical_ver}') is already registered "
                "in this workspace."
            ) from exc
        raise


def list_workspace_dependencies(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Dependency], int]:
    total = count_dependencies_for_team(
        session,
        organization_id=organization_id,
        team_id=team_id,
    )
    items = list_dependencies_for_team(
        session,
        organization_id=organization_id,
        team_id=team_id,
        limit=limit,
        offset=offset,
    )
    return items, total


def get_workspace_dependency(
    session: Session,
    *,
    organization_id: uuid.UUID,
    team_id: uuid.UUID,
    dependency_id: uuid.UUID,
) -> Dependency:
    dependency = get_dependency_for_team(
        session,
        organization_id=organization_id,
        team_id=team_id,
        dependency_id=dependency_id,
    )
    if dependency is None:
        raise DependencyNotFoundError("Dependency not found.")
    return dependency
