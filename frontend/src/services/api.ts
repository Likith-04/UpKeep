import type { HealthResponse } from '../types/health'

const DEFAULT_API_BASE_URL = 'http://localhost:8000'
const REQUEST_TIMEOUT_MS = 5000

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

export async function fetchBackendHealth(): Promise<HealthResponse> {
  const controller = new AbortController()
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
  const url = `${getApiBaseUrl()}/api/health`

  try {
    const response = await fetch(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })

    if (!response.ok) {
      throw new ApiError(
        `Backend responded with HTTP ${response.status}.`,
        response.status,
      )
    }

    const payload: unknown = await response.json()
    if (!isValidHealthResponse(payload)) {
      throw new ApiError('Backend returned an unexpected health response format.')
    }

    return payload
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiError(
        `Request to ${url} timed out after ${REQUEST_TIMEOUT_MS / 1000} seconds.`,
      )
    }
    if (error instanceof SyntaxError) {
      throw new ApiError('Backend returned invalid JSON.')
    }
    throw new ApiError(
      `Unable to reach the backend API at ${getApiBaseUrl()}. Make sure FastAPI is running.`,
    )
  } finally {
    window.clearTimeout(timeoutId)
  }
}
