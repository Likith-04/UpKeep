import { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { LoadingState } from './components/common/LoadingState'
import { AppLayout } from './components/layout/AppLayout'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ActivityPage } from './pages/ActivityPage'
import { DependenciesPage } from './pages/DependenciesPage'
import { DependencyDetailPage } from './pages/DependencyDetailPage'
import { LoginPage } from './pages/LoginPage'
import { OnboardingPage } from './pages/OnboardingPage'
import { OverviewPage } from './pages/OverviewPage'
import { SecurityPage } from './pages/SecurityPage'
import { SettingsPage } from './pages/SettingsPage'
import { fetchBackendHealth } from './services/api'
import type { ConnectionState, HealthResponse } from './types/health'

function AuthenticatedShell() {
  const { activeWorkspace, workspaceVersion } = useAuth()
  const [connectionState, setConnectionState] = useState<ConnectionState>('loading')
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [workspaceLabel, setWorkspaceLabel] = useState(
    activeWorkspace
      ? `${activeWorkspace.organization_name} / ${activeWorkspace.team_name}`
      : 'No Workspace',
  )

  useEffect(() => {
    if (activeWorkspace) {
      setWorkspaceLabel(`${activeWorkspace.organization_name} / ${activeWorkspace.team_name}`)
    }
  }, [activeWorkspace])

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
      <Routes key={workspaceVersion}>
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
        <Route path="/onboarding" element={<OnboardingPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppLayout>
  )
}

export function AppContent() {
  const { status, activeWorkspace, authError } = useAuth()

  if (status === 'loading') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <LoadingState message="Checking your UPkeep session…" />
      </div>
    )
  }

  if (status === 'unauthenticated') {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage sessionMessage={authError} />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }

  if (!activeWorkspace) {
    return (
      <Routes>
        <Route path="/onboarding" element={<OnboardingPage />} />
        <Route path="*" element={<Navigate to="/onboarding" replace />} />
      </Routes>
    )
  }

  return <AuthenticatedShell />
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppContent />
      </AuthProvider>
    </BrowserRouter>
  )
}
