from typing import Literal

from pydantic import BaseModel


class RootResponse(BaseModel):
    """Response model for the root welcome endpoint."""

    message: str
    status: Literal["running"]


class HealthResponse(BaseModel):
    """Response model for the application health endpoint."""

    status: Literal["healthy"]
    application: str
    version: str
