import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes.auth import router as auth_router
from app.api.routes.dependencies import router as dependencies_router
from app.api.routes.health import router as health_router
from app.api.routes.internal import router as internal_router
from app.api.routes.orgs import router as orgs_router
from app.api.routes.scans import router as scans_router
from app.api.routes.workspace import router as workspace_router
from app.core.config import settings
from app.core.logging_config import configure_logging, log_event
from app.schemas.health import RootResponse

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the UPkeep FastAPI application."""
    configure_logging()

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Backend API for the UPkeep open-source dependency monitoring platform.",
    )

    # Centralized CORS configuration — explicit origins only (wildcards rejected in config.py).
    # Credentials are required for HttpOnly server-side session cookies when frontend/backend
    # run on different development origins.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Request-ID"],
    )

    @application.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        started = time.monotonic()
        response = await call_next(request)
        duration_ms = int(round((time.monotonic() - started) * 1000))
        response.headers["X-Request-ID"] = request_id
        log_event(
            logger,
            logging.INFO,
            "http.request",
            "HTTP request handled",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response

    register_exception_handlers(application)

    @application.get("/", response_model=RootResponse, tags=["root"], summary="API root")
    def read_root() -> RootResponse:
        return RootResponse(message="Welcome to UPkeep API", status="running")

    application.include_router(health_router, prefix="/api")
    application.include_router(auth_router, prefix="/api")
    application.include_router(orgs_router, prefix="/api")
    application.include_router(workspace_router, prefix="/api")
    application.include_router(dependencies_router, prefix="/api")
    application.include_router(scans_router, prefix="/api")
    application.include_router(internal_router, prefix="/api")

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
        log_event(
            logger,
            logging.ERROR,
            "http.unhandled_exception",
            "Unhandled server error",
            error_type=type(exc).__name__,
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected internal error occurred."},
        )


app = create_app()
