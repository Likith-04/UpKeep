export type Role = 'admin' | 'manager' | 'member'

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
}

export interface AuthMeResponse {
  user: UserProfile
  csrf_token: string
  active_workspace: ActiveWorkspace | null
  organizations: OrganizationMembershipSummary[]
  google_oauth_configured: boolean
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
  role: Role
  team_ids: string[]
}

export interface OrgSettingsResponse {
  organization_id: string
  scan_interval_hours: number
}
