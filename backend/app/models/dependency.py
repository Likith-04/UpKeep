import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.scan_run import ScanRun
    from app.models.team import Team


class Dependency(Base):
    """Registered open-source package scoped to an organization and team."""

    __tablename__ = "dependencies"
    __table_args__ = (
        # Composite FK guarantees team_id actually belongs to organization_id.
        ForeignKeyConstraint(
            ["organization_id", "team_id"],
            ["teams.organization_id", "teams.id"],
            ondelete="RESTRICT",
            name="fk_dependencies_org_team_teams",
        ),
        UniqueConstraint(
            "team_id",
            "ecosystem",
            "normalized_package_name",
            "canonical_version",
            name="uq_dependencies_team_canonical_identity",
        ),
        CheckConstraint("length(btrim(package_name)) > 0", name="package_name_not_blank"),
        CheckConstraint(
            "length(btrim(normalized_package_name)) > 0",
            name="normalized_package_name_not_blank",
        ),
        CheckConstraint("length(btrim(ecosystem)) > 0", name="ecosystem_not_blank"),
        CheckConstraint(
            "length(btrim(installed_version)) > 0",
            name="installed_version_not_blank",
        ),
        CheckConstraint(
            "length(btrim(canonical_version)) > 0",
            name="canonical_version_not_blank",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
    )
    package_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_package_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    ecosystem: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PyPI",
        server_default=text("'PyPI'"),
    )
    installed_version: Mapped[str] = mapped_column(String(128), nullable=False)
    canonical_version: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    team: Mapped["Team"] = relationship(back_populates="dependencies")
    # Restrictive deletion: historical scan records are never auto-deleted.
    scan_runs: Mapped[list["ScanRun"]] = relationship(
        back_populates="dependency",
        passive_deletes=True,
    )
