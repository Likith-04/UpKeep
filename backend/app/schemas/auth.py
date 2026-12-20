import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["admin", "manager", "member"]
AssignableRole = Literal["member", "manager"]
JoinCodeStatus = Literal["active", "revoked", "expired", "exhausted"]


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
    is_demo: bool = False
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
    is_demo: bool = False


class AuthConfigResponse(BaseModel):
    google_oauth_configured: bool
    demo_login_enabled: bool


class DemoLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=1, max_length=256)


class AuthMeResponse(BaseModel):
    user: UserResponse
    csrf_token: str
    active_workspace: ActiveWorkspaceResponse | None = None
    organizations: list[OrganizationMembershipSummary]
    google_oauth_configured: bool
    demo_login_enabled: bool = False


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
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=320)
    role: AssignableRole
    team_ids: list[uuid.UUID] = Field(..., min_length=1)


class UpdateMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: AssignableRole | None = None
    team_ids: list[uuid.UUID] | None = None


class MemberResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: Role
    team_ids: list[uuid.UUID]
    created_at: datetime


class CreateJoinCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    team_id: uuid.UUID
    expires_in_hours: int = Field(default=168, ge=1, le=720)
    max_redemptions: int = Field(default=20, ge=1, le=1000)


class JoinCodeResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    team_id: uuid.UUID
    team_name: str
    created_by_user_id: uuid.UUID
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    max_redemptions: int
    redemption_count: int
    status: JoinCodeStatus


class JoinCodeCreatedResponse(JoinCodeResponse):
    """Returned ONCE immediately upon creation; plaintext code is never retrievable again."""

    code: str


class RedeemJoinCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=8, max_length=128)


class RedeemJoinCodeResponse(BaseModel):
    workspace: ActiveWorkspaceResponse
    already_member: bool


class OrgSettingsUpdateRequest(BaseModel):
    scan_interval_hours: int = Field(..., ge=1, le=720)


class OrgSettingsResponse(BaseModel):
    organization_id: uuid.UUID
    scan_interval_hours: int
