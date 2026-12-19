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

export class ApiError extends Error {
  readonly status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim()
  const baseUrl = configured || DEFAULT_API_BASE_URL
  return baseUrl.replace(/\/+$/, '')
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
    method?: 'GET' | 'POST'
    body?: unknown
    timeoutMs?: number
    signal?: AbortSignal
    allowStatuses?: number[]
  } = {},
): Promise<T> {
  const {
    method = 'GET',
    body,
    timeoutMs = REQUEST_TIMEOUT_MS,
    signal: externalSignal,
    allowStatuses = [],
  } = options

  const url = `${getApiBaseUrl()}${path}`
  const merged = mergeSignals(timeoutMs, externalSignal)

  try {
    const response = await fetch(url, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      signal: merged.signal,
    })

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
      `Unable to reach the backend API at ${getApiBaseUrl()}. Make sure FastAPI is running.`,
    )
  } finally {
    merged.cleanup()
  }
}

export async function fetchBackendHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const payload = await requestJson<unknown>('/api/health', { signal })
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
