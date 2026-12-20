import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AppContent } from './App'
import { AuthProvider } from './context/AuthContext'

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const healthPayload = {
  status: 'healthy',
  application: 'UPkeep API',
  version: '0.2.0',
}

function makeAuthMe(role: 'admin' | 'manager' | 'member' = 'admin', hasWorkspace = true) {
  const workspace = hasWorkspace
    ? {
        organization_id: 'org-1',
        organization_name: 'UPkeep Org',
        organization_slug: 'upkeep-org',
        team_id: 'team-1',
        team_name: 'Core Team',
        team_slug: 'core-team',
        role,
        scan_interval_hours: 24,
      }
    : null

  return {
    user: {
      id: 'user-1',
      auth_provider: 'google',
      email: 'dev@example.com',
      email_verified: true,
      display_name: 'Dev User',
      picture_url: null,
    },
    csrf_token: 'csrf-test-token',
    active_workspace: workspace,
    organizations: workspace
      ? [
          {
            organization_id: 'org-1',
            organization_name: 'UPkeep Org',
            organization_slug: 'upkeep-org',
            role,
            scan_interval_hours: 24,
            teams: [
              {
                id: 'team-1',
                organization_id: 'org-1',
                name: 'Core Team',
                slug: 'core-team',
                role,
              },
            ],
          },
        ]
      : [],
    google_oauth_configured: true,
  }
}

const summaryPayload = {
  organization_name: 'UPkeep Org',
  organization_slug: 'upkeep-org',
  team_name: 'Core Team',
  team_slug: 'core-team',
  app_version: '0.2.0',
  environment: 'development',
  total_dependencies: 2,
  requiring_attention: 1,
  with_known_vulnerabilities: 1,
  updates_available: 1,
  incomplete_assessments: 1,
  never_scanned: 0,
  healthy_dependencies: 0,
  osv_clean_verified: 0,
  recent_scans: [
    {
      scan_id: 'scan-1',
      dependency_id: 'dep-1',
      package_name: 'pillow',
      normalized_package_name: 'pillow',
      installed_version: '9.0.0',
      status: 'completed',
      started_at: '2026-12-19T12:00:00Z',
      completed_at: '2026-12-19T12:00:02Z',
      duration_ms: 2000,
      error_summary: null,
      provider_statuses: [
        { provider: 'pypi', status: 'success', http_status_code: 200, error_message: null, fetched_at: '2026-12-19T12:00:01Z' },
        { provider: 'osv', status: 'success', http_status_code: 200, error_message: null, fetched_at: '2026-12-19T12:00:01Z' },
        { provider: 'github', status: 'success', http_status_code: 200, error_message: null, fetched_at: '2026-12-19T12:00:02Z' },
      ],
    },
  ],
}

const depListPayload = {
  items: [
    {
      id: 'dep-1',
      organization_id: 'org-1',
      team_id: 'team-1',
      package_name: 'pillow',
      normalized_package_name: 'pillow',
      ecosystem: 'PyPI',
      installed_version: '9.0.0',
      canonical_version: '9',
      created_at: '2026-12-19T10:00:00Z',
      updated_at: '2026-12-19T10:00:00Z',
      latest_scan: {
        scan_id: 'scan-1',
        status: 'completed',
        started_at: '2026-12-19T12:00:00Z',
        completed_at: '2026-12-19T12:00:02Z',
        latest_version: '13.0.0',
        security: 'vulnerabilities_detected',
        version_freshness: 'update_available',
        repository_maintenance: 'recently_active',
        overall_indicator: 'needs_attention',
        vulnerability_count: 88,
        stars: 14101,
        archived: false,
      },
    },
  ],
  total: 2,
  limit: 10,
  offset: 0,
}

const scanDetailComplete = {
  id: 'scan-1',
  dependency_id: 'dep-1',
  status: 'completed',
  started_at: '2026-12-19T12:00:00Z',
  completed_at: '2026-12-19T12:00:02Z',
  error_summary: null,
  package_name: 'pillow',
  normalized_package_name: 'pillow',
  installed_version: '9.0.0',
  canonical_version: '9',
  provider_statuses: [
    { provider: 'pypi', status: 'success', http_status_code: 200, error_message: null, fetched_at: '2026-12-19T12:00:01Z' },
    { provider: 'osv', status: 'success', http_status_code: 200, error_message: null, fetched_at: '2026-12-19T12:00:01Z' },
    { provider: 'github', status: 'success', http_status_code: 200, error_message: null, fetched_at: '2026-12-19T12:00:02Z' },
  ],
  metadata: {
    latest_version: '13.0.0',
    description: 'Python Imaging Library (Fork)',
    source_repository_url: 'https://github.com/python-pillow/Pillow',
    latest_release_date: '2026-10-17T00:00:00Z',
    fetched_at: '2026-12-19T12:00:01Z',
  },
  vulnerabilities: [
    {
      id: 'v-1',
      advisory_id: 'GHSA-test-0001',
      summary: 'Buffer overflow in image decoder',
      severity: 'HIGH',
      affected_ranges: [{ type: 'ECOSYSTEM' }],
      references: [{ type: 'ADVISORY', url: 'https://osv.dev/vulnerability/GHSA-test-0001' }],
      fetched_at: '2026-12-19T12:00:01Z',
    },
    {
      id: 'v-2',
      advisory_id: 'PYSEC-2026-0002',
      summary: 'Advisory with no severity label',
      severity: null,
      affected_ranges: [],
      references: [],
      fetched_at: '2026-12-19T12:00:01Z',
    },
  ],
  repository_health: {
    repository_url: 'https://github.com/python-pillow/Pillow',
    stars: 14101,
    forks: 2729,
    open_issues: 108,
    last_pushed_at: '2026-12-19T09:00:00Z',
    archived: false,
    fetched_at: '2026-12-19T12:00:02Z',
  },
  health_indicators: {
    security: 'vulnerabilities_detected',
    version_freshness: 'update_available',
    repository_maintenance: 'recently_active',
    overall_indicator: 'needs_attention',
    inactivity_threshold_days: 365,
    vulnerability_count: 2,
  },
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <AppContent />
      </AuthProvider>
    </MemoryRouter>,
  )
}

describe('UPkeep M8–M9 Authenticated Frontend', () => {
  const fetchMock = vi.fn<typeof fetch>()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockReset()
  })

  it('redirects unauthenticated visitors to Google Login page and hides demo login when disabled', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse({ detail: 'Auth required' }, 401)
      if (url.endsWith('/api/auth/config')) {
        return jsonResponse({ google_oauth_configured: true, demo_login_enabled: false })
      }
      return jsonResponse({}, 404)
    })

    renderAt('/')
    await waitFor(() => {
      expect(screen.getByText('Continue with Google')).toBeInTheDocument()
    })
    expect(screen.queryByText('Demo Access')).not.toBeInTheDocument()
  })

  it('shows Demo Access when enabled, handles errors, and logs into demo workspace', async () => {
    let attempts = 0
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse({ detail: 'Auth required' }, 401)
      if (url.endsWith('/api/auth/config')) {
        return jsonResponse({ google_oauth_configured: true, demo_login_enabled: true })
      }
      if (url.endsWith('/api/auth/demo/login') && init?.method === 'POST') {
        attempts += 1
        if (attempts === 1) return jsonResponse({ detail: 'Invalid email or password.' }, 401)
        const authMe = makeAuthMe('manager', true)
        return jsonResponse({
          ...authMe,
          active_workspace: { ...authMe.active_workspace!, is_demo: true },
        })
      }
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/workspace/summary')) return jsonResponse(summaryPayload)
      return jsonResponse({}, 404)
    })

    renderAt('/')
    await waitFor(() => {
      expect(screen.getByText('Demo Access')).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'manager@upkeep.demo' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'wrong' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Invalid email or password.')
    })

    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'valid-pass' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => {
      expect(screen.getByText('Total monitored')).toBeInTheDocument()
    })
    expect(screen.getByText('Role: Manager')).toBeInTheDocument()
  })

  it('shows all 3 onboarding options (Create, Join, Waiting) when user has no organization', async () => {
    fetchMock.mockImplementation(async (input) => {
      if (String(input).endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('admin', false))
      return jsonResponse({}, 404)
    })

    renderAt('/')
    await waitFor(() => {
      expect(screen.getByText('Create an Organization')).toBeInTheDocument()
    })
    expect(screen.getByText('Join an Organization')).toBeInTheDocument()
    expect(screen.getByText('Waiting for an Administrator')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Copy email' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Refresh membership' })).toBeInTheDocument()
  })

  it('redeems a join code from onboarding and enters workspace as Member', async () => {
    let joined = false
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) {
        return jsonResponse(joined ? makeAuthMe('member', true) : makeAuthMe('admin', false))
      }
      if (url.endsWith('/api/orgs/join') && init?.method === 'POST') {
        joined = true
        return jsonResponse({
          workspace: makeAuthMe('member', true).active_workspace,
          already_member: false,
        })
      }
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/workspace/summary')) return jsonResponse(summaryPayload)
      return jsonResponse({}, 404)
    })

    renderAt('/')
    await waitFor(() => {
      expect(screen.getByLabelText('Team join code')).toBeInTheDocument()
    })
    fireEvent.change(screen.getByLabelText('Team join code'), {
      target: { value: 'UPK-ABCDE-FGHIJ-KLMNO-PQRST-UVWXYZ' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Join organization' }))

    await waitFor(() => {
      expect(screen.getByText('Total monitored')).toBeInTheDocument()
    })
    expect(screen.getByText('Role: Member')).toBeInTheDocument()
  })

  it('renders Overview with real summary metrics and recent scan activity', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('admin'))
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/workspace/summary')) return jsonResponse(summaryPayload)
      return jsonResponse({}, 404)
    })

    renderAt('/')

    await waitFor(() => {
      expect(screen.getByText('Total monitored')).toBeInTheDocument()
    })
    expect(screen.getByText('Recent scan activity')).toBeInTheDocument()
    expect(screen.getByText('pillow')).toBeInTheDocument()
    expect(screen.getByText('Connected')).toBeInTheDocument()
    expect(screen.getByText('Role: Admin')).toBeInTheDocument()
  })

  it('hides Register and Scan mutation controls for Member role', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('member'))
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.includes('/api/dependencies')) return jsonResponse(depListPayload)
      return jsonResponse({}, 404)
    })

    renderAt('/dependencies')

    await waitFor(() => {
      expect(screen.getByText('pillow')).toBeInTheDocument()
    })
    expect(screen.getByText('Read-only access')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Register dependency' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Scan' })).not.toBeInTheDocument()
  })

  it('handles logout cleanly with CSRF header and returns to Login', async () => {
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('admin'))
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/workspace/summary')) return jsonResponse(summaryPayload)
      if (url.endsWith('/api/auth/logout') && init?.method === 'POST') {
        const headers = new Headers(init.headers)
        expect(headers.get('X-CSRF-Token')).toBe('csrf-test-token')
        return new Response(null, { status: 204 })
      }
      return jsonResponse({}, 404)
    })

    renderAt('/')
    await waitFor(() => {
      expect(screen.getByText('Total monitored')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
    await waitFor(() => {
      expect(screen.getByText('Continue with Google')).toBeInTheDocument()
    })
  })

  it('renders empty state on Dependencies when no packages exist', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('manager'))
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.includes('/api/dependencies')) {
        return jsonResponse({ items: [], total: 0, limit: 10, offset: 0 })
      }
      return jsonResponse({}, 404)
    })

    renderAt('/dependencies')

    await waitFor(() => {
      expect(screen.getByText('No dependencies registered yet')).toBeInTheDocument()
    })
  })

  it('validates registration input and handles duplicate 409 conflict with CSRF header', async () => {
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('manager'))
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.includes('/api/dependencies') && (!init?.method || init.method === 'GET')) {
        return jsonResponse(depListPayload)
      }
      if (url.endsWith('/api/dependencies') && init?.method === 'POST') {
        const headers = new Headers(init.headers)
        expect(headers.get('X-CSRF-Token')).toBe('csrf-test-token')
        return jsonResponse({ detail: "Dependency 'pillow' (version '9') is already registered in this workspace." }, 409)
      }
      return jsonResponse({}, 404)
    })

    renderAt('/dependencies')
    await waitFor(() => {
      expect(screen.getByText('pillow')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Register dependency' }))
    fireEvent.change(screen.getByLabelText('Package name'), { target: { value: '../bad' } })
    fireEvent.change(screen.getByLabelText('Installed version'), { target: { value: '1.0.0' } })
    fireEvent.click(screen.getAllByRole('button', { name: 'Register dependency' })[1])

    expect(screen.getByRole('alert')).toHaveTextContent('Enter a valid PyPI package name')

    fireEvent.change(screen.getByLabelText('Package name'), { target: { value: 'pillow' } })
    fireEvent.change(screen.getByLabelText('Installed version'), { target: { value: '9.0.0' } })
    fireEvent.click(screen.getAllByRole('button', { name: 'Register dependency' })[1])

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('already registered')
    })
  })

  it('displays Dependency Details, preserves Unknown severity, and triggers scan', async () => {
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('admin'))
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/dependencies/dep-1')) return jsonResponse(depListPayload.items[0])
      if (url.endsWith('/api/dependencies/dep-1/scans/latest')) return jsonResponse(scanDetailComplete)
      if (url.includes('/api/dependencies/dep-1/scans?')) {
        return jsonResponse({ items: [scanDetailComplete], total: 1, limit: 5, offset: 0 })
      }
      if (url.endsWith('/api/dependencies/dep-1/scans') && init?.method === 'POST') {
        return jsonResponse(
          {
            ...scanDetailComplete,
            status: 'partial',
            error_summary: 'github: rate limited',
          },
          201,
        )
      }
      return jsonResponse({}, 404)
    })

    renderAt('/dependencies/dep-1')

    await waitFor(() => {
      expect(screen.getByText('Python Imaging Library (Fork)')).toBeInTheDocument()
    })
    expect(screen.getByText('GHSA-test-0001')).toBeInTheDocument()
    expect(screen.getByText('PYSEC-2026-0002')).toBeInTheDocument()
    expect(screen.getAllByText('Unknown').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('14,101')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Run scan' }))

    await waitFor(() => {
      expect(screen.getByRole('status')).toHaveTextContent('Partial scan completed')
    })
  })

  it('renders Security, Activity, and Settings pages cleanly for Admin', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('admin'))
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/health/ready')) {
        return jsonResponse({ status: 'ready', database: 'connected' })
      }
      if (url.endsWith('/api/orgs/org-1/teams')) {
        return jsonResponse([{ id: 'team-1', organization_id: 'org-1', name: 'Core Team', slug: 'core-team', role: 'admin' }])
      }
      if (url.endsWith('/api/orgs/org-1/join-codes')) {
        return jsonResponse([])
      }
      if (url.endsWith('/api/orgs/org-1/members')) {
        return jsonResponse([
          {
            user_id: 'user-1',
            email: 'dev@example.com',
            display_name: 'Dev User',
            role: 'admin',
            team_ids: ['team-1'],
            created_at: '2026-12-19T10:00:00Z',
          },
          {
            user_id: 'user-2',
            email: 'member@example.com',
            display_name: 'Member User',
            role: 'member',
            team_ids: ['team-1'],
            created_at: '2026-12-19T10:05:00Z',
          },
        ])
      }
      if (url.includes('/api/workspace/security')) {
        return jsonResponse({
          items: [
            {
              id: 'sec-1',
              scan_id: 'scan-1',
              dependency_id: 'dep-1',
              package_name: 'pillow',
              normalized_package_name: 'pillow',
              installed_version: '9.0.0',
              advisory_id: 'GHSA-sec-1',
              severity: 'CRITICAL',
              summary: 'Critical issue',
              affected_ranges: [],
              references: [],
              scanned_at: '2026-12-19T12:00:02Z',
              is_latest_scan: true,
            },
          ],
          total: 1,
          limit: 20,
          offset: 0,
        })
      }
      if (url.includes('/api/workspace/activity')) {
        return jsonResponse({
          items: summaryPayload.recent_scans,
          total: 1,
          limit: 15,
          offset: 0,
        })
      }
      return jsonResponse({}, 404)
    })

    const { unmount } = renderAt('/security')
    await waitFor(() => {
      expect(screen.getByText('GHSA-sec-1')).toBeInTheDocument()
    })
    unmount()

    const { unmount: unmount2 } = renderAt('/activity')
    await waitFor(() => {
      expect(screen.getByText('View scan')).toBeInTheDocument()
    })
    unmount2()

    renderAt('/settings')
    await waitFor(() => {
      expect(screen.getByText('Platform & workspace status')).toBeInTheDocument()
    })
    expect(screen.getByText('Automated scan schedule')).toBeInTheDocument()
    expect(screen.getByText('Teams & member access')).toBeInTheDocument()
    expect(screen.getByText('Team join codes')).toBeInTheDocument()
    // Wait for async loadAdminData() to populate the member table rows.
    expect(await screen.findByText('member@example.com')).toBeInTheDocument()
    expect(
      await screen.findByRole('button', { name: 'Promote to Manager' }),
    ).toBeInTheDocument()
    // Admin role must NOT be selectable in direct add dropdown
    const roleSelect = screen.getByLabelText('Member role')
    expect(roleSelect).not.toHaveTextContent('Admin')
  })

  it('hides Admin membership and join-code controls from Manager role', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/auth/me')) return jsonResponse(makeAuthMe('manager'))
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/health/ready')) {
        return jsonResponse({ status: 'ready', database: 'connected' })
      }
      return jsonResponse({}, 404)
    })

    renderAt('/settings')
    await waitFor(() => {
      expect(screen.getByText('Platform & workspace status')).toBeInTheDocument()
    })
    expect(screen.queryByText('Teams & member access')).not.toBeInTheDocument()
    expect(screen.queryByText('Team join codes')).not.toBeInTheDocument()
  })
})
