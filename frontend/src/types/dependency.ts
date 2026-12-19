export interface DependencyLatestScanSummary {
  scan_id: string
  status: 'pending' | 'running' | 'completed' | 'partial' | 'failed'
  started_at: string
  completed_at: string | null
  latest_version: string | null
  security: 'vulnerabilities_detected' | 'no_known_vulnerabilities' | 'unknown'
  version_freshness: 'up_to_date' | 'update_available' | 'ahead_of_latest' | 'unknown'
  repository_maintenance: 'recently_active' | 'inactive' | 'archived' | 'unknown'
  overall_indicator: 'needs_attention' | 'incomplete_assessment' | 'monitor' | 'healthy'
  vulnerability_count: number | null
  stars: number | null
  archived: boolean | null
}

export interface Dependency {
  id: string
  organization_id: string
  team_id: string
  package_name: string
  normalized_package_name: string
  ecosystem: string
  installed_version: string
  canonical_version: string
  created_at: string
  updated_at: string
  latest_scan: DependencyLatestScanSummary | null
}

export interface DependencyListResponse {
  items: Dependency[]
  total: number
  limit: number
  offset: number
}

export interface DependencyCreateInput {
  package_name: string
  installed_version: string
}

export interface ProviderStatus {
  provider: 'pypi' | 'osv' | 'github'
  status:
    | 'success'
    | 'failed'
    | 'rate_limited'
    | 'not_found'
    | 'not_applicable'
    | 'unavailable'
  http_status_code: number | null
  error_message: string | null
  fetched_at: string | null
}

export interface PackageMetadata {
  latest_version: string | null
  description: string | null
  source_repository_url: string | null
  latest_release_date: string | null
  fetched_at: string
}

export interface Vulnerability {
  id: string
  advisory_id: string
  summary: string | null
  severity: string | null
  affected_ranges: Record<string, unknown>[]
  references: Record<string, unknown>[]
  fetched_at: string
}

export interface RepositoryHealth {
  repository_url: string
  stars: number | null
  forks: number | null
  open_issues: number | null
  last_pushed_at: string | null
  archived: boolean | null
  fetched_at: string
}

export interface HealthIndicators {
  security: 'vulnerabilities_detected' | 'no_known_vulnerabilities' | 'unknown'
  version_freshness: 'up_to_date' | 'update_available' | 'ahead_of_latest' | 'unknown'
  repository_maintenance: 'recently_active' | 'inactive' | 'archived' | 'unknown'
  overall_indicator: 'needs_attention' | 'incomplete_assessment' | 'monitor' | 'healthy'
  inactivity_threshold_days: number
  vulnerability_count: number | null
}

export interface ScanSummary {
  id: string
  dependency_id: string
  status: 'pending' | 'running' | 'completed' | 'partial' | 'failed'
  started_at: string
  completed_at: string | null
  error_summary: string | null
}

export interface ScanListResponse {
  items: ScanSummary[]
  total: number
  limit: number
  offset: number
}

export interface ScanDetail extends ScanSummary {
  package_name: string
  normalized_package_name: string
  installed_version: string
  canonical_version: string
  provider_statuses: ProviderStatus[]
  metadata: PackageMetadata | null
  vulnerabilities: Vulnerability[]
  repository_health: RepositoryHealth | null
  health_indicators: HealthIndicators
}

export interface WorkspaceActivityItem {
  scan_id: string
  dependency_id: string
  package_name: string
  normalized_package_name: string
  installed_version: string
  status: 'pending' | 'running' | 'completed' | 'partial' | 'failed'
  started_at: string
  completed_at: string | null
  duration_ms: number | null
  error_summary: string | null
  provider_statuses: ProviderStatus[]
}

export interface WorkspaceActivityListResponse {
  items: WorkspaceActivityItem[]
  total: number
  limit: number
  offset: number
}

export interface WorkspaceSecurityFinding {
  id: string
  scan_id: string
  dependency_id: string
  package_name: string
  normalized_package_name: string
  installed_version: string
  advisory_id: string
  severity: string | null
  summary: string | null
  affected_ranges: Record<string, unknown>[]
  references: Record<string, unknown>[]
  scanned_at: string
  is_latest_scan: boolean
}

export interface WorkspaceSecurityListResponse {
  items: WorkspaceSecurityFinding[]
  total: number
  limit: number
  offset: number
}

export interface WorkspaceSummary {
  organization_name: string
  organization_slug: string
  team_name: string
  team_slug: string
  app_version: string
  environment: string
  total_dependencies: number
  requiring_attention: number
  with_known_vulnerabilities: number
  updates_available: number
  incomplete_assessments: number
  never_scanned: number
  healthy_dependencies: number
  osv_clean_verified: number
  recent_scans: WorkspaceActivityItem[]
}
