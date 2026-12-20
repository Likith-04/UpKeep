import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from 'react'
import {
  demoLoginRequest,
  fetchCurrentAuth,
  logoutSession,
  setCsrfToken,
  setUnauthorizedHandler,
  switchActiveWorkspace,
} from '../services/api'
import type {
  ActiveWorkspace,
  OrganizationMembershipSummary,
  Role,
  UserProfile,
} from '../types/auth'

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated'

interface AuthContextValue {
  status: AuthStatus
  user: UserProfile | null
  activeWorkspace: ActiveWorkspace | null
  organizations: OrganizationMembershipSummary[]
  googleOAuthConfigured: boolean
  role: Role | null
  canMutate: boolean
  isAdmin: boolean
  workspaceVersion: number
  authError: string | null
  refreshAuth: () => Promise<void>
  loginWithDemo: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  switchWorkspace: (organizationId: string, teamId: string) => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<UserProfile | null>(null)
  const [activeWorkspace, setActiveWorkspace] = useState<ActiveWorkspace | null>(null)
  const [organizations, setOrganizations] = useState<OrganizationMembershipSummary[]>([])
  const [googleOAuthConfigured, setGoogleOAuthConfigured] = useState(true)
  const [workspaceVersion, setWorkspaceVersion] = useState(0)
  const [authError, setAuthError] = useState<string | null>(null)

  const clearAuth = useCallback((message: string | null = null) => {
    setCsrfToken(null)
    setUser(null)
    setActiveWorkspace(null)
    setOrganizations([])
    setStatus('unauthenticated')
    setAuthError(message)
  }, [])

  const refreshAuth = useCallback(async () => {
    try {
      const me = await fetchCurrentAuth()
      if (!me) {
        clearAuth(null)
        return
      }
      setUser(me.user)
      setActiveWorkspace(me.active_workspace)
      setOrganizations(me.organizations)
      setGoogleOAuthConfigured(me.google_oauth_configured)
      setAuthError(null)
      setStatus('authenticated')
      setWorkspaceVersion((v) => v + 1)
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Unable to verify session.')
      setStatus('unauthenticated')
    }
  }, [clearAuth])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearAuth('Your session has expired. Please sign in again.')
    })
    void refreshAuth()
    return () => setUnauthorizedHandler(null)
  }, [clearAuth, refreshAuth])

  const loginWithDemo = useCallback(async (email: string, password: string) => {
    const me = await demoLoginRequest(email, password)
    setUser(me.user)
    setActiveWorkspace(me.active_workspace)
    setOrganizations(me.organizations)
    setGoogleOAuthConfigured(me.google_oauth_configured)
    setAuthError(null)
    setStatus('authenticated')
    setWorkspaceVersion((v) => v + 1)
  }, [])

  const logout = useCallback(async () => {
    try {
      await logoutSession()
    } finally {
      clearAuth(null)
    }
  }, [clearAuth])

  const switchWorkspace = useCallback(
    async (organizationId: string, teamId: string) => {
      const next = await switchActiveWorkspace(organizationId, teamId)
      setActiveWorkspace(next)
      setWorkspaceVersion((v) => v + 1)
    },
    [],
  )

  const role = activeWorkspace?.role ?? null
  const canMutate = role === 'admin' || role === 'manager'
  const isAdmin = role === 'admin'

  return (
    <AuthContext.Provider
      value={{
        status,
        user,
        activeWorkspace,
        organizations,
        googleOAuthConfigured,
        role,
        canMutate,
        isAdmin,
        workspaceVersion,
        authError,
        refreshAuth,
        loginWithDemo,
        logout,
        switchWorkspace,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider.')
  }
  return ctx
}
