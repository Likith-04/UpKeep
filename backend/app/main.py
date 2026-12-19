import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes.dependencies import router as dependencies_router
from app.api.routes.health import router as health_router
from app.api.routes.scans import router as scans_router
from app.api.routes.workspace import router as workspace_router
from app.core.config import settings
from app.schemas.health import RootResponse

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the UPkeep FastAPI application."""
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Backend API for the UPkeep open-source dependency monitoring platform.",
    )

    # Centralized CORS configuration — explicit origins only; credentials disabled in M1
    # because no cookies or credentialed browser requests are used yet.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    register_exception_handlers(application)

    @application.get("/", response_model=RootResponse, tags=["root"], summary="API root")
    def read_root() -> RootResponse:
        return RootResponse(message="Welcome to UPkeep API", status="running")

    application.include_router(health_router, prefix="/api")
    application.include_router(workspace_router, prefix="/api")
    application.include_router(dependencies_router, prefix="/api")
    application.include_router(scans_router, prefix="/api")

    return application


def register_exception_handlers(application: FastAPI) -> None:
    """Register clean JSON error handlers that do not expose internal details."""

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Request validation failed.",
                "errors": jsonable_encoder(exc.errors()),
            },
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        _request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled server error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected internal error occurred."},
        )


app = create_app()
