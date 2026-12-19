import { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from './components/layout/AppLayout'
import { ActivityPage } from './pages/ActivityPage'
import { DependenciesPage } from './pages/DependenciesPage'
import { DependencyDetailPage } from './pages/DependencyDetailPage'
import { OverviewPage } from './pages/OverviewPage'
import { SecurityPage } from './pages/SecurityPage'
import { SettingsPage } from './pages/SettingsPage'
import { fetchBackendHealth } from './services/api'
import type { ConnectionState, HealthResponse } from './types/health'

export function AppContent() {
  const [connectionState, setConnectionState] = useState<ConnectionState>('loading')
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [workspaceLabel, setWorkspaceLabel] = useState('Local Workspace / Default')

  const checkHealth = useCallback(async () => {
    setConnectionState('loading')
    try {
      const response = await fetchBackendHealth()
      setHealth(response)
      setConnectionState('connected')
    } catch {
      setHealth(null)
      setConnectionState('disconnected')
    }
  }, [])

  useEffect(() => {
    void checkHealth()
  }, [checkHealth])

  return (
    <AppLayout
      connectionState={connectionState}
      onRetryConnection={() => void checkHealth()}
      workspaceLabel={workspaceLabel}
    >
      <Routes>
        <Route
          path="/"
          element={<OverviewPage onWorkspaceLabel={setWorkspaceLabel} />}
        />
        <Route path="/dependencies" element={<DependenciesPage />} />
        <Route
          path="/dependencies/:dependencyId"
          element={<DependencyDetailPage />}
        />
        <Route path="/security" element={<SecurityPage />} />
        <Route path="/activity" element={<ActivityPage />} />
        <Route
          path="/settings"
          element={<SettingsPage connectionState={connectionState} health={health} />}
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppLayout>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppContent />
    </BrowserRouter>
  )
}
