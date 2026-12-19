export interface HealthResponse {
  status: 'healthy'
  application: string
  version: string
}

export interface ReadinessResponse {
  status: 'ready' | 'not_ready'
  database: 'connected' | 'unavailable'
}

export type ConnectionState = 'loading' | 'connected' | 'disconnected'
