export type Role = 'admin' | 'manager' | 'member'
export type AssignableRole = 'member' | 'manager'
export type JoinCodeStatus = 'active' | 'revoked' | 'expired' | 'exhausted'

export interface UserProfile {
  id: string
  auth_provider: string
  email: string
  email_verified: boolean
  display_name: string
  picture_url: string | null
}

export interface TeamSummary {
  id: string
  organization_id: string
  name: string
  slug: string
  role: Role
}

export interface OrganizationMembershipSummary {
  organization_id: string
  organization_name: string
  organization_slug: string
  role: Role
  scan_interval_hours: number
  is_demo?: boolean
  teams: TeamSummary[]
}

export interface ActiveWorkspace {
  organization_id: string
  organization_name: string
  organization_slug: string
  team_id: string
  team_name: string
  team_slug: string
  role: Role
  scan_interval_hours: number
  is_demo?: boolean
}

export interface AuthConfigResponse {
  google_oauth_configured: boolean
  demo_login_enabled: boolean
}

export interface AuthMeResponse {
  user: UserProfile
  csrf_token: string
  active_workspace: ActiveWorkspace | null
  organizations: OrganizationMembershipSummary[]
  google_oauth_configured: boolean
  demo_login_enabled?: boolean
}

export interface MemberResponse {
  user_id: string
  email: string
  display_name: string
  role: Role
  team_ids: string[]
  created_at: string
}

export interface CreateOrganizationInput {
  organization_name: string
  team_name: string
  organization_slug?: string
  team_slug?: string
}

export interface AddMemberInput {
  email: string
  role: AssignableRole
  team_ids: string[]
}

export interface UpdateMemberInput {
  role?: AssignableRole
  team_ids?: string[]
}

export interface JoinCodeResponse {
  id: string
  organization_id: string
  team_id: string
  team_name: string
  created_by_user_id: string
  created_at: string
  expires_at: string
  revoked_at: string | null
  max_redemptions: number
  redemption_count: number
  status: JoinCodeStatus
}

export interface JoinCodeCreatedResponse extends JoinCodeResponse {
  code: string
}

export interface CreateJoinCodeInput {
  team_id: string
  expires_in_hours?: number
  max_redemptions?: number
}

export interface RedeemJoinCodeResponse {
  workspace: ActiveWorkspace
  already_member: boolean
}

export interface OrgSettingsResponse {
  organization_id: string
  scan_interval_hours: number
}
