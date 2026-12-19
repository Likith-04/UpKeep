import hmac
import logging
from typing import Any

from fastapi import APIRouter, Header, HTTPException, status

from app.core.config import settings
from app.core.logging_config import log_event
from app.services.scheduler_service import run_scheduled_scans

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal", tags=["internal"])


@router.post(
    "/scans/run",
    summary="Execute one bounded scheduled scan batch (protected internal endpoint)",
)
def trigger_scheduled_scans(
    x_scheduler_secret: str | None = Header(default=None, alias="X-Scheduler-Secret"),
) -> dict[str, Any]:
    """Protected endpoint for Cloud Scheduler / cron; fails closed when unconfigured."""
    configured = settings.SCHEDULER_SECRET
    if not configured or not configured.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internal scheduler endpoint is disabled (SCHEDULER_SECRET not configured).",
        )
    if not x_scheduler_secret or not hmac.compare_digest(x_scheduler_secret, configured):
        log_event(
            logger,
            logging.WARNING,
            "scheduler.unauthorized",
            "Rejected unauthorized internal scheduler call",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid scheduler credential.",
        )

    return run_scheduled_scans()
