import json
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "UPkeep API"
    APP_VERSION: str = "0.2.0"
    APP_ENV: str = "development"
    # Optional path to built React SPA (set in single-origin production Dockerfile).
    STATIC_DIR: str | None = None
    BACKEND_CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
    ]
    FRONTEND_URL: str = "http://localhost:5173"

    # Database configuration (PostgreSQL 18 / Google Cloud SQL PostgreSQL 18 compatible).
    DATABASE_URL: str | None = Field(default=None, repr=False)
    TEST_DATABASE_URL: str | None = Field(default=None, repr=False)
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=50)
    DB_MAX_OVERFLOW: int = Field(default=5, ge=0, le=50)
    DB_POOL_TIMEOUT_SECONDS: int = Field(default=30, ge=1, le=120)
    DB_CONNECT_TIMEOUT_SECONDS: int = Field(default=10, ge=1, le=60)

    # Google OAuth 2.0 / OpenID Connect (M8)
    GOOGLE_CLIENT_ID: str | None = Field(default=None, repr=False)
    GOOGLE_CLIENT_SECRET: str | None = Field(default=None, repr=False)
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/auth/google/callback"
    SESSION_SECRET: str | None = Field(default=None, repr=False)
    SESSION_COOKIE_NAME: str = "upkeep_session"
    SESSION_COOKIE_SECURE: bool | None = None
    SESSION_TTL_HOURS: int = Field(default=24, ge=1, le=168)
    OAUTH_STATE_TTL_MINUTES: int = Field(default=10, ge=1, le=30)

    # External provider HTTP & scan settings (M3-M6, M9)
    HTTP_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0.0, le=60.0)
    HTTP_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    HTTP_RETRY_BACKOFF_SECONDS: float = Field(default=0.5, ge=0.0, le=10.0)
    HTTP_MAX_RESPONSE_BYTES: int = Field(default=5 * 1024 * 1024, ge=1024, le=25 * 1024 * 1024)
    GITHUB_TOKEN: str | None = Field(default=None, repr=False)
    REPO_INACTIVITY_THRESHOLD_DAYS: int = Field(default=365, ge=1, le=3650)
    HTTP_USER_AGENT: str = "UPkeep/0.2.0 (+dependency-monitoring)"

    # Automated scanning & reliability (M9)
    SCHEDULER_SECRET: str | None = Field(default=None, repr=False)
    DEFAULT_SCAN_INTERVAL_HOURS: int = Field(default=24, ge=1, le=720)
    SCHEDULER_BATCH_SIZE: int = Field(default=10, ge=1, le=100)
    SCHEDULER_MAX_RUNTIME_SECONDS: int = Field(default=120, ge=10, le=600)
    SCAN_STALE_TIMEOUT_MINUTES: int = Field(default=10, ge=1, le=120)

    # Restricted assessor demo authentication (M10.2) — disabled by default.
    DEMO_LOGIN_ENABLED: bool = False
    DEMO_LOGIN_MAX_ATTEMPTS_PER_EMAIL: int = Field(default=8, ge=1, le=50)
    DEMO_LOGIN_MAX_ATTEMPTS_PER_SOURCE: int = Field(default=20, ge=1, le=200)
    DEMO_LOGIN_WINDOW_MINUTES: int = Field(default=15, ge=1, le=120)
    DEMO_SCAN_MAX_PER_WINDOW: int = Field(default=15, ge=1, le=100)
    DEMO_SCAN_WINDOW_MINUTES: int = Field(default=10, ge=1, le=120)
    DEMO_DEFAULT_EXPIRY_DAYS: int = Field(default=30, ge=1, le=365)

    @property
    def cookie_secure(self) -> bool:
        if self.SESSION_COOKIE_SECURE is not None:
            return self.SESSION_COOKIE_SECURE
        return self.APP_ENV.strip().lower() not in {"development", "test"}

    @property
    def google_oauth_configured(self) -> bool:
        return bool(
            self.GOOGLE_CLIENT_ID
            and self.GOOGLE_CLIENT_ID.strip()
            and self.GOOGLE_CLIENT_SECRET
            and self.GOOGLE_CLIENT_SECRET.strip()
        )

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("BACKEND_CORS_ORIGINS JSON value must be a list")
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        raise ValueError("BACKEND_CORS_ORIGINS must be a list or comma-separated string")

    @field_validator("BACKEND_CORS_ORIGINS", mode="after")
    @classmethod
    def reject_wildcard_origin(cls, origins: list[str]) -> list[str]:
        if "*" in origins:
            raise ValueError(
                "Wildcard '*' is not allowed in BACKEND_CORS_ORIGINS; configure explicit origins."
            )
        return origins


settings = Settings()
