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
}

export interface DependencyListResponse {
  items: Dependency[]
  total: number
  limit: number
  offset: number
}

export interface ProviderStatus {
  provider: 'pypi' | 'osv' | 'github'
  status: 'success' | 'failed' | 'not_applicable' | 'unavailable'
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
