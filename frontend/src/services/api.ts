import type {
  ActiveWorkspace,
  AddMemberInput,
  AuthConfigResponse,
  AuthMeResponse,
  CreateJoinCodeInput,
  CreateOrganizationInput,
  JoinCodeCreatedResponse,
  JoinCodeResponse,
  MemberResponse,
  OrgSettingsResponse,
  RedeemJoinCodeResponse,
  TeamSummary,
  UpdateMemberInput,
} from '../types/auth'
import type {
  Dependency,
  DependencyCreateInput,
  DependencyListResponse,
  ScanDetail,
  ScanListResponse,
  WorkspaceActivityListResponse,
  WorkspaceSecurityListResponse,
  WorkspaceSummary,
} from '../types/dependency'
import type { HealthResponse, ReadinessResponse } from '../types/health'

const DEFAULT_API_BASE_URL = 'http://localhost:8000'
const REQUEST_TIMEOUT_MS = 8000
// Synchronous backend scan may retry up to 3 external providers with backoff.
const SCAN_TIMEOUT_MS = 45000

// Kept strictly in memory (never localStorage or sessionStorage).
let inMemoryCsrfToken: string | null = null
let unauthorizedHandler: (() => void) | null = null

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

export class ApiError extends Error {
  readonly status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL
  if (configured !== undefined && configured !== '') {
    return configured.trim().replace(/\/+$/, '')
  }
  // Empty string supports same-origin Docker/Nginx reverse proxy (`/api/...`).
  if (configured === '') {
    return ''
  }
  return DEFAULT_API_BASE_URL
}

export function getGoogleLoginUrl(redirectTo = '/'): string {
  const qs = new URLSearchParams({ redirect_to: redirectTo })
  return `${getApiBaseUrl()}/api/auth/google/login?${qs.toString()}`
}

function isValidHealthResponse(data: unknown): data is HealthResponse {
  if (typeof data !== 'object' || data === null) {
    return false
  }
  const candidate = data as Record<string, unknown>
  return (
    candidate.status === 'healthy' &&
    typeof candidate.application === 'string' &&
    candidate.application.length > 0 &&
    typeof candidate.version === 'string' &&
    candidate.version.length > 0
  )
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (typeof payload === 'object' && payload !== null && 'detail' in payload) {
    const detail = (payload as { detail: unknown }).detail
    if (typeof detail === 'string' && detail.trim()) {
      return detail
    }
  }
  return fallback
}

function mergeSignals(
  timeoutMs: number,
  externalSignal?: AbortSignal,
): { signal: AbortSignal; cleanup: () => void; timedOut: () => boolean } {
  const controller = new AbortController()
  let didTimeout = false

  const timeoutId = window.setTimeout(() => {
    didTimeout = true
    controller.abort()
  }, timeoutMs)

  const onExternalAbort = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort()
    } else {
      externalSignal.addEventListener('abort', onExternalAbort, { once: true })
    }
  }

  return {
    signal: controller.signal,
    timedOut: () => didTimeout,
    cleanup: () => {
      window.clearTimeout(timeoutId)
      if (externalSignal) {
        externalSignal.removeEventListener('abort', onExternalAbort)
      }
    },
  }
}

async function requestJson<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
    body?: unknown
    timeoutMs?: number
    signal?: AbortSignal
    allowStatuses?: number[]
    suppressUnauthorizedCallback?: boolean
  } = {},
): Promise<T> {
  const {
    method = 'GET',
    body,
    timeoutMs = REQUEST_TIMEOUT_MS,
    signal: externalSignal,
    allowStatuses = [],
    suppressUnauthorizedCallback = false,
  } = options

  const url = `${getApiBaseUrl()}${path}`
  const merged = mergeSignals(timeoutMs, externalSignal)
  const isMutating = method !== 'GET'

  try {
    const response = await fetch(url, {
      method,
      credentials: 'include',
      headers: {
        Accept: 'application/json',
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(isMutating && inMemoryCsrfToken ? { 'X-CSRF-Token': inMemoryCsrfToken } : {}),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      signal: merged.signal,
    })

    if (response.status === 401 && !suppressUnauthorizedCallback && unauthorizedHandler) {
      unauthorizedHandler()
    }

    if (!response.ok && !allowStatuses.includes(response.status)) {
      let detail = `Backend responded with HTTP ${response.status}.`
      try {
        const errPayload: unknown = await response.json()
        detail = extractErrorMessage(errPayload, detail)
      } catch {
        // Keep HTTP status message when response body is not JSON.
      }
      throw new ApiError(detail, response.status)
    }

    if (response.status === 204) {
      return undefined as T
    }
    return (await response.json()) as T
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      if (merged.timedOut()) {
        throw new ApiError(
          `Request to ${url} timed out after ${timeoutMs / 1000} seconds.`,
        )
      }
      throw error
    }
    if (error instanceof SyntaxError) {
      throw new ApiError('Backend returned invalid JSON.')
    }
    throw new ApiError(
      `Unable to reach the backend API${getApiBaseUrl() ? ` at ${getApiBaseUrl()}` : ''}. Make sure FastAPI is running.`,
    )
  } finally {
    merged.cleanup()
  }
}

export async function fetchBackendHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const payload = await requestJson<unknown>('/api/health', {
    signal,
    suppressUnauthorizedCallback: true,
  })
  if (!isValidHealthResponse(payload)) {
    throw new ApiError('Backend returned an unexpected health response format.')
  }
  return payload
}

export async function fetchDatabaseReadiness(
  signal?: AbortSignal,
): Promise<ReadinessResponse> {
  return requestJson<ReadinessResponse>('/api/health/ready', {
    signal,
    allowStatuses: [503],
    suppressUnauthorizedCallback: true,
  })
}

export async function fetchAuthConfig(signal?: AbortSignal): Promise<AuthConfigResponse> {
  return requestJson<AuthConfigResponse>('/api/auth/config', {
    signal,
    suppressUnauthorizedCallback: true,
  })
}

export async function demoLoginRequest(
  email: string,
  password: string,
): Promise<AuthMeResponse> {
  const data = await requestJson<AuthMeResponse>('/api/auth/demo/login', {
    method: 'POST',
    body: { email, password },
    suppressUnauthorizedCallback: true,
  })
  setCsrfToken(data.csrf_token)
  return data
}

export async function fetchCurrentAuth(signal?: AbortSignal): Promise<AuthMeResponse | null> {
  try {
    const data = await requestJson<AuthMeResponse>('/api/auth/me', {
      signal,
      suppressUnauthorizedCallback: true,
    })
    setCsrfToken(data.csrf_token)
    return data
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      setCsrfToken(null)
      return null
    }
    throw error
  }
}

export async function logoutSession(): Promise<void> {
  await requestJson<void>('/api/auth/logout', {
    method: 'POST',
    suppressUnauthorizedCallback: true,
  })
  setCsrfToken(null)
}

export async function createOrganization(
  input: CreateOrganizationInput,
): Promise<ActiveWorkspace> {
  return requestJson<ActiveWorkspace>('/api/orgs', {
    method: 'POST',
    body: input,
  })
}

export async function switchActiveWorkspace(
  organization_id: string,
  team_id: string,
): Promise<ActiveWorkspace> {
  return requestJson<ActiveWorkspace>('/api/orgs/active', {
    method: 'POST',
    body: { organization_id, team_id },
  })
}

export async function fetchOrgTeams(
  orgId: string,
  signal?: AbortSignal,
): Promise<TeamSummary[]> {
  return requestJson<TeamSummary[]>(`/api/orgs/${orgId}/teams`, { signal })
}

export async function createOrgTeam(orgId: string, name: string): Promise<TeamSummary> {
  return requestJson<TeamSummary>(`/api/orgs/${orgId}/teams`, {
    method: 'POST',
    body: { name },
  })
}

export async function fetchOrgMembers(
  orgId: string,
  signal?: AbortSignal,
): Promise<MemberResponse[]> {
  return requestJson<MemberResponse[]>(`/api/orgs/${orgId}/members`, { signal })
}

export async function assignOrgMember(
  orgId: string,
  input: AddMemberInput,
): Promise<MemberResponse> {
  return requestJson<MemberResponse>(`/api/orgs/${orgId}/members`, {
    method: 'POST',
    body: input,
  })
}

export async function updateOrgMember(
  orgId: string,
  userId: string,
  input: UpdateMemberInput,
): Promise<MemberResponse> {
  return requestJson<MemberResponse>(`/api/orgs/${orgId}/members/${userId}`, {
    method: 'PATCH',
    body: input,
  })
}

export async function removeOrgMember(orgId: string, userId: string): Promise<void> {
  return requestJson<void>(`/api/orgs/${orgId}/members/${userId}`, {
    method: 'DELETE',
  })
}

export async function fetchOrgJoinCodes(
  orgId: string,
  signal?: AbortSignal,
): Promise<JoinCodeResponse[]> {
  return requestJson<JoinCodeResponse[]>(`/api/orgs/${orgId}/join-codes`, { signal })
}

export async function createOrgJoinCode(
  orgId: string,
  input: CreateJoinCodeInput,
): Promise<JoinCodeCreatedResponse> {
  return requestJson<JoinCodeCreatedResponse>(`/api/orgs/${orgId}/join-codes`, {
    method: 'POST',
    body: input,
  })
}

export async function revokeOrgJoinCode(
  orgId: string,
  codeId: string,
): Promise<JoinCodeResponse> {
  return requestJson<JoinCodeResponse>(`/api/orgs/${orgId}/join-codes/${codeId}`, {
    method: 'DELETE',
  })
}

export async function replaceOrgJoinCode(
  orgId: string,
  codeId: string,
): Promise<JoinCodeCreatedResponse> {
  return requestJson<JoinCodeCreatedResponse>(`/api/orgs/${orgId}/join-codes/${codeId}/replace`, {
    method: 'POST',
  })
}

export async function redeemJoinCode(code: string): Promise<RedeemJoinCodeResponse> {
  return requestJson<RedeemJoinCodeResponse>('/api/orgs/join', {
    method: 'POST',
    body: { code },
  })
}

export async function updateOrgSettings(
  orgId: string,
  scan_interval_hours: number,
): Promise<OrgSettingsResponse> {
  return requestJson<OrgSettingsResponse>(`/api/orgs/${orgId}/settings`, {
    method: 'PATCH',
    body: { scan_interval_hours },
  })
}

export async function fetchWorkspaceSummary(
  signal?: AbortSignal,
): Promise<WorkspaceSummary> {
  return requestJson<WorkspaceSummary>('/api/workspace/summary', { signal })
}

export async function fetchDependencies(
  params: {
    limit?: number
    offset?: number
    search?: string
    status?: string
  } = {},
  signal?: AbortSignal,
): Promise<DependencyListResponse> {
  const qs = new URLSearchParams()
  if (params.limit !== undefined) qs.set('limit', String(params.limit))
  if (params.offset !== undefined) qs.set('offset', String(params.offset))
  if (params.search?.trim()) qs.set('search', params.search.trim())
  if (params.status && params.status !== 'all') qs.set('status', params.status)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return requestJson<DependencyListResponse>(`/api/dependencies${suffix}`, { signal })
}

export async function registerDependency(
  input: DependencyCreateInput,
): Promise<Dependency> {
  return requestJson<Dependency>('/api/dependencies', {
    method: 'POST',
    body: input,
  })
}

export async function fetchDependencyById(
  dependencyId: string,
  signal?: AbortSignal,
): Promise<Dependency> {
  return requestJson<Dependency>(`/api/dependencies/${dependencyId}`, { signal })
}

export async function triggerDependencyScan(
  dependencyId: string,
  signal?: AbortSignal,
): Promise<ScanDetail> {
  return requestJson<ScanDetail>(`/api/dependencies/${dependencyId}/scans`, {
    method: 'POST',
    timeoutMs: SCAN_TIMEOUT_MS,
    signal,
  })
}

export async function fetchDependencyScans(
  dependencyId: string,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ScanListResponse> {
  const qs = new URLSearchParams()
  if (params.limit !== undefined) qs.set('limit', String(params.limit))
  if (params.offset !== undefined) qs.set('offset', String(params.offset))
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return requestJson<ScanListResponse>(
    `/api/dependencies/${dependencyId}/scans${suffix}`,
    { signal },
  )
}

export async function fetchLatestDependencyScan(
  dependencyId: string,
  signal?: AbortSignal,
): Promise<ScanDetail | null> {
  try {
    return await requestJson<ScanDetail>(
      `/api/dependencies/${dependencyId}/scans/latest`,
      { signal },
    )
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null
    }
    throw error
  }
}

export async function fetchDependencyScanDetail(
  dependencyId: string,
  scanId: string,
  signal?: AbortSignal,
): Promise<ScanDetail> {
  return requestJson<ScanDetail>(
    `/api/dependencies/${dependencyId}/scans/${scanId}`,
    { signal },
  )
}

export async function fetchWorkspaceSecurity(
  params: { limit?: number; offset?: number; severity?: string } = {},
  signal?: AbortSignal,
): Promise<WorkspaceSecurityListResponse> {
  const qs = new URLSearchParams()
  if (params.limit !== undefined) qs.set('limit', String(params.limit))
  if (params.offset !== undefined) qs.set('offset', String(params.offset))
  if (params.severity && params.severity !== 'ALL') qs.set('severity', params.severity)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return requestJson<WorkspaceSecurityListResponse>(
    `/api/workspace/security${suffix}`,
    { signal },
  )
}

export async function fetchWorkspaceActivity(
  params: { limit?: number; offset?: number; status?: string } = {},
  signal?: AbortSignal,
): Promise<WorkspaceActivityListResponse> {
  const qs = new URLSearchParams()
  if (params.limit !== undefined) qs.set('limit', String(params.limit))
  if (params.offset !== undefined) qs.set('offset', String(params.offset))
  if (params.status && params.status !== 'all') qs.set('status', params.status)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return requestJson<WorkspaceActivityListResponse>(
    `/api/workspace/activity${suffix}`,
    { signal },
  )
}
