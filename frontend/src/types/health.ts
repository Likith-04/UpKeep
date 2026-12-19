export interface HealthResponse {
  status: 'healthy'
  application: string
  version: string
}

export type ConnectionState = 'loading' | 'connected' | 'disconnected'
