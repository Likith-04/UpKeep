import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.scan_run import ScanRun


class RepositoryHealth(Base):
    """Normalized GitHub repository activity snapshot (at most one per scan)."""

    __tablename__ = "repository_health"
    __table_args__ = (
        UniqueConstraint("scan_run_id", name="uq_repository_health_scan_run_id"),
        CheckConstraint("length(btrim(repository_url)) > 0", name="repository_url_not_blank"),
        CheckConstraint("stars IS NULL OR stars >= 0", name="stars_non_negative"),
        CheckConstraint("forks IS NULL OR forks >= 0", name="forks_non_negative"),
        CheckConstraint(
            "open_issues IS NULL OR open_issues >= 0",
            name="open_issues_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    scan_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scan_runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    repository_url: Mapped[str] = mapped_column(Text, nullable=False)
    stars: Mapped[int | None] = mapped_column(Integer, nullable=True)
    forks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    open_issues: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_pushed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    archived: Mapped[bool | None] = mapped_column(nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    scan_run: Mapped["ScanRun"] = relationship(back_populates="repository_health")
