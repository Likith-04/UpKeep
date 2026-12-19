import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, desc, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.dependency import Dependency
    from app.models.package_metadata import PackageMetadata
    from app.models.raw_api_response import RawApiResponse
    from app.models.repository_health import RepositoryHealth
    from app.models.vulnerability import Vulnerability


class ScanRun(Base):
    """Execution record for a dependency scan across external providers."""

    __tablename__ = "scan_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'partial', 'failed')",
            name="valid_status",
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= started_at",
            name="completed_after_started",
        ),
        Index("ix_scan_runs_dependency_started_at", "dependency_id", desc("started_at")),
        Index(
            "uq_scan_runs_one_active_per_dependency",
            "dependency_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    dependency_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dependencies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    dependency: Mapped["Dependency"] = relationship(back_populates="scan_runs")
    # Restrictive deletion: raw and normalized provider records must survive.
    raw_api_responses: Mapped[list["RawApiResponse"]] = relationship(
        back_populates="scan_run",
        passive_deletes=True,
    )
    package_metadata: Mapped["PackageMetadata | None"] = relationship(
        back_populates="scan_run",
        uselist=False,
        passive_deletes=True,
    )
    vulnerabilities: Mapped[list["Vulnerability"]] = relationship(
        back_populates="scan_run",
        passive_deletes=True,
    )
    repository_health: Mapped["RepositoryHealth | None"] = relationship(
        back_populates="scan_run",
        uselist=False,
        passive_deletes=True,
    )
