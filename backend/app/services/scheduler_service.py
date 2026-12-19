import logging
import time
from collections.abc import Callable
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import log_event
from app.database.session import get_session_factory
from app.models import Dependency
from app.services.scan_service import (
    ScanAlreadyInProgressError,
    execute_dependency_scan,
    recover_stale_scans,
)

logger = logging.getLogger(__name__)


def select_due_dependencies(
    session: Session,
    *,
    batch_size: int,
) -> list[Dependency]:
    """Select dependencies due for scheduled scanning respecting each org's interval.

    Excludes any dependency that already has an active pending/running scan and
    orders never-scanned dependencies first, then oldest scan timestamp.
    """
    sql = text(
        """
        SELECT d.id
        FROM dependencies AS d
        JOIN organizations AS o ON o.id = d.organization_id
        LEFT JOIN LATERAL (
            SELECT sr.started_at
            FROM scan_runs AS sr
            WHERE sr.dependency_id = d.id
            ORDER BY sr.started_at DESC, sr.id DESC
            LIMIT 1
        ) AS ls ON TRUE
        WHERE NOT EXISTS (
            SELECT 1
            FROM scan_runs AS active
            WHERE active.dependency_id = d.id
              AND active.status IN ('pending', 'running')
        )
        AND (
            ls.started_at IS NULL
            OR ls.started_at < (NOW() - make_interval(hours => o.scan_interval_hours))
        )
        ORDER BY ls.started_at ASC NULLS FIRST, d.id ASC
        LIMIT :batch_size
        """
    )
    dep_ids = list(session.scalars(sql, {"batch_size": batch_size}).all())
    if not dep_ids:
        return []
    deps = list(session.query(Dependency).filter(Dependency.id.in_(dep_ids)).all())
    by_id = {d.id: d for d in deps}
    return [by_id[did] for did in dep_ids if did in by_id]


def run_scheduled_scans(
    *,
    session_factory: Callable[[], Session] | None = None,
    http_client: httpx.Client | None = None,
    batch_size: int | None = None,
    max_runtime_seconds: int | None = None,
    stale_timeout_minutes: int | None = None,
) -> dict[str, Any]:
    """Execute one bounded automated scan batch (Cloud Scheduler / CLI friendly)."""
    make_session = session_factory if session_factory is not None else get_session_factory()
    limit = batch_size if batch_size is not None else settings.SCHEDULER_BATCH_SIZE
    max_runtime = (
        max_runtime_seconds
        if max_runtime_seconds is not None
        else settings.SCHEDULER_MAX_RUNTIME_SECONDS
    )

    started = time.monotonic()
    recovered = recover_stale_scans(
        session_factory=make_session,
        stale_after_minutes=stale_timeout_minutes,
    )

    with make_session() as session:
        due = select_due_dependencies(session, batch_size=limit)

    completed = 0
    partial = 0
    failed = 0
    skipped = 0
    timed_out = False

    for dependency in due:
        if (time.monotonic() - started) >= max_runtime:
            timed_out = True
            log_event(
                logger,
                logging.WARNING,
                "scheduler.budget_reached",
                "Scheduler reached max runtime budget; stopping batch",
                max_runtime_seconds=max_runtime,
                remaining=len(due) - (completed + partial + failed + skipped),
            )
            break

        try:
            result = execute_dependency_scan(
                dependency=dependency,
                session_factory=make_session,
                http_client=http_client,
            )
            if result.status == "completed":
                completed += 1
            elif result.status == "partial":
                partial += 1
            else:
                failed += 1
        except ScanAlreadyInProgressError:
            skipped += 1
        except Exception as exc:
            failed += 1
            log_event(
                logger,
                logging.ERROR,
                "scheduler.scan_error",
                "Scheduled dependency scan raised unexpected exception",
                dependency_id=str(dependency.id),
                error_type=type(exc).__name__,
            )

    duration_ms = int(round((time.monotonic() - started) * 1000))
    summary: dict[str, Any] = {
        "recovered_stale": recovered,
        "selected": len(due),
        "completed": completed,
        "partial": partial,
        "failed": failed,
        "skipped": skipped,
        "timed_out": timed_out,
        "duration_ms": duration_ms,
    }
    log_event(logger, logging.INFO, "scheduler.batch_finished", "Scheduled scan batch finished", **summary)
    return summary
