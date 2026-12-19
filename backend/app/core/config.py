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
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"
    BACKEND_CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
    ]

    # Database configuration (PostgreSQL 18 / Google Cloud SQL PostgreSQL 18 compatible).
    # repr=False prevents accidental credential exposure in debug/exception reprs.
    DATABASE_URL: str | None = Field(default=None, repr=False)
    TEST_DATABASE_URL: str | None = Field(default=None, repr=False)
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=50)
    DB_MAX_OVERFLOW: int = Field(default=5, ge=0, le=50)
    DB_POOL_TIMEOUT_SECONDS: int = Field(default=30, ge=1, le=120)
    DB_CONNECT_TIMEOUT_SECONDS: int = Field(default=10, ge=1, le=60)

    # Temporary controlled development/test workspace slugs (V1 pre-auth).
    # Dependency endpoints fail closed when APP_ENV is not 'development' or 'test'.
    DEV_WORKSPACE_ORG_SLUG: str = "local-workspace"
    DEV_WORKSPACE_TEAM_SLUG: str = "default"

    # External provider HTTP & scan settings (M3-M6)
    HTTP_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0.0, le=60.0)
    HTTP_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    HTTP_RETRY_BACKOFF_SECONDS: float = Field(default=0.5, ge=0.0, le=10.0)
    HTTP_MAX_RESPONSE_BYTES: int = Field(default=5 * 1024 * 1024, ge=1024, le=25 * 1024 * 1024)
    # Optional read-only GitHub token (higher rate limits). Never log or return it.
    GITHUB_TOKEN: str | None = Field(default=None, repr=False)
    # Repository inactivity threshold in days for maintenance health dimension.
    REPO_INACTIVITY_THRESHOLD_DAYS: int = Field(default=365, ge=1, le=3650)
    # Custom User-Agent header sent to external providers (recommended by PyPI & GitHub).
    HTTP_USER_AGENT: str = "UPkeep/0.1.0 (+dependency-monitoring)"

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
