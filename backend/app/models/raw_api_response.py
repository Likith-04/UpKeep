import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.scan_run import ScanRun


class RawApiResponse(Base):
    """Recorded external provider response or failure owned strictly via scan_run."""

    __tablename__ = "raw_api_responses"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('pypi', 'osv', 'github')",
            name="valid_provider",
        ),
        CheckConstraint(
            "(success = TRUE AND response_json IS NOT NULL AND jsonb_typeof(response_json) IN ('object', 'array')) OR (success = FALSE)",
            name="success_requires_payload",
        ),
        CheckConstraint(
            "status_code IS NULL OR (status_code >= 100 AND status_code <= 599)",
            name="valid_http_status_code",
        ),
        Index("ix_raw_api_responses_scan_run_provider", "scan_run_id", "provider"),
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
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    response_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSONB(none_as_null=True),
        nullable=True,
    )
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    scan_run: Mapped["ScanRun"] = relationship(back_populates="raw_api_responses")
