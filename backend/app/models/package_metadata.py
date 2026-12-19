import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.scan_run import ScanRun


class PackageMetadata(Base):
    """Normalized package metadata snapshot extracted from PyPI (at most one per scan)."""

    __tablename__ = "package_metadata"
    __table_args__ = (
        UniqueConstraint("scan_run_id", name="uq_package_metadata_scan_run_id"),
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
    latest_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_repository_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    latest_release_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    scan_run: Mapped["ScanRun"] = relationship(back_populates="package_metadata")
