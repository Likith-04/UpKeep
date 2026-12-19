from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.database.session import check_database_readiness
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Application liveness check")
def get_health() -> HealthResponse:
    """Report whether the FastAPI backend process is running (database-independent)."""
    return HealthResponse(
        status="healthy",
        application=settings.APP_NAME,
        version=settings.APP_VERSION,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
    summary="Database readiness check",
)
def get_readiness() -> JSONResponse:
    """Verify lightweight PostgreSQL connectivity (SELECT 1) without exposing details."""
    if check_database_readiness():
        payload = ReadinessResponse(status="ready", database="connected")
        return JSONResponse(status_code=200, content=payload.model_dump())

    payload = ReadinessResponse(status="not_ready", database="unavailable")
    return JSONResponse(status_code=503, content=payload.model_dump())
