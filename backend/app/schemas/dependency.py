import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DependencyCreateRequest(BaseModel):
    """Request body for registering a dependency in the controlled dev workspace.

    extra='forbid' ensures callers cannot inject organization_id or team_id overrides.
    """

    model_config = ConfigDict(extra="forbid")

    package_name: str = Field(..., min_length=1, max_length=255)
    installed_version: str = Field(..., min_length=1, max_length=128)


class DependencyResponse(BaseModel):
    """Response representation for a registered dependency."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    team_id: uuid.UUID
    package_name: str
    normalized_package_name: str
    ecosystem: str
    installed_version: str
    canonical_version: str
    created_at: datetime
    updated_at: datetime


class DependencyListResponse(BaseModel):
    """Paginated dependency listing response."""

    items: list[DependencyResponse]
    total: int
    limit: int
    offset: int
