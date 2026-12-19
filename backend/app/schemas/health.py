from typing import Literal

from pydantic import BaseModel


class RootResponse(BaseModel):
    """Response model for the root welcome endpoint."""

    message: str
    status: Literal["running"]


class HealthResponse(BaseModel):
    """Response model for the database-independent liveness endpoint."""

    status: Literal["healthy"]
    application: str
    version: str


class ReadinessResponse(BaseModel):
    """Response model for the database readiness probe endpoint."""

    status: Literal["ready", "not_ready"]
    database: Literal["connected", "unavailable"]
