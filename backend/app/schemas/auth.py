import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["admin", "manager", "member"]


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    auth_provider: str
    email: str
    email_verified: bool
    display_name: str
    picture_url: str | None = None


class TeamSummary(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    role: Role


class OrganizationMembershipSummary(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    role: Role
    scan_interval_hours: int
    teams: list[TeamSummary]


class ActiveWorkspaceResponse(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    team_id: uuid.UUID
    team_name: str
    team_slug: str
    role: Role
    scan_interval_hours: int


class AuthMeResponse(BaseModel):
    user: UserResponse
    csrf_token: str
    active_workspace: ActiveWorkspaceResponse | None = None
    organizations: list[OrganizationMembershipSummary]
    google_oauth_configured: bool


class CreateOrganizationRequest(BaseModel):
    organization_name: str = Field(..., min_length=2, max_length=120)
    organization_slug: str | None = Field(default=None, min_length=2, max_length=120)
    team_name: str = Field(..., min_length=2, max_length=120)
    team_slug: str | None = Field(default=None, min_length=2, max_length=120)


class CreateTeamRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=120)


class SwitchWorkspaceRequest(BaseModel):
    organization_id: uuid.UUID
    team_id: uuid.UUID


class AddMemberRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    role: Role
    team_ids: list[uuid.UUID] = Field(default_factory=list)


class MemberResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: Role
    team_ids: list[uuid.UUID]
    created_at: datetime


class OrgSettingsUpdateRequest(BaseModel):
    scan_interval_hours: int = Field(..., ge=1, le=720)


class OrgSettingsResponse(BaseModel):
    organization_id: uuid.UUID
    scan_interval_hours: int
