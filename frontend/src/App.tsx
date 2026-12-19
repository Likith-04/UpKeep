import { useCallback, useEffect, useState } from 'react'
import { AppLayout } from './components/layout/AppLayout'
import { Dashboard } from './pages/Dashboard'
import { fetchBackendHealth } from './services/api'
import type { ConnectionState, HealthResponse } from './types/health'

export default function App() {
  const [connectionState, setConnectionState] = useState<ConnectionState>('loading')
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [lastCheckedAt, setLastCheckedAt] = useState<Date | null>(null)

  const checkHealth = useCallback(async () => {
    setConnectionState('loading')
    setErrorMessage(null)

    try {
      const response = await fetchBackendHealth()
      setHealth(response)
      setConnectionState('connected')
      setLastCheckedAt(new Date())
    } catch (error) {
      setHealth(null)
      setConnectionState('disconnected')
      setErrorMessage(
        error instanceof Error
          ? error.message
          : 'An unexpected error occurred while contacting the backend.',
      )
    }
  }, [])

  useEffect(() => {
    void checkHealth()
  }, [checkHealth])

  return (
    <AppLayout connectionState={connectionState}>
      <Dashboard
        connectionState={connectionState}
        health={health}
        errorMessage={errorMessage}
        lastCheckedAt={lastCheckedAt}
        onRetry={() => void checkHealth()}
      />
    </AppLayout>
  )
}
