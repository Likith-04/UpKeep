import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AppContent } from './App'

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const healthPayload = {
  status: 'healthy',
  application: 'UPkeep API',
  version: '0.1.0',
}

const summaryPayload = {
  organization_name: 'UPkeep Local Workspace',
  organization_slug: 'local-workspace',
  team_name: 'Default Team',
  team_slug: 'default',
  app_version: '0.1.0',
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
      <AppContent />
    </MemoryRouter>,
  )
}

describe('UPkeep M7 Frontend', () => {
  const fetchMock = vi.fn<typeof fetch>()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockReset()
  })

  it('renders Overview with real summary metrics and recent scan activity', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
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
  })

  it('shows error state when backend is unavailable on Overview', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

    renderAt('/')

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeInTheDocument()
    })
    expect(screen.getByText('Unable to load workspace summary')).toBeInTheDocument()
    expect(screen.getByText('Disconnected')).toBeInTheDocument()
  })

  it('renders empty state on Dependencies when no packages exist', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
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

  it('validates registration input and handles duplicate 409 conflict', async () => {
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.includes('/api/dependencies') && (!init?.method || init.method === 'GET')) {
        return jsonResponse(depListPayload)
      }
      if (url.endsWith('/api/dependencies') && init?.method === 'POST') {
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

  it('registers a dependency successfully and shows Scan now CTA', async () => {
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.includes('/api/dependencies') && (!init?.method || init.method === 'GET')) {
        return jsonResponse(depListPayload)
      }
      if (url.endsWith('/api/dependencies') && init?.method === 'POST') {
        return jsonResponse(
          {
            id: 'dep-new',
            organization_id: 'org-1',
            team_id: 'team-1',
            package_name: 'Click',
            normalized_package_name: 'click',
            ecosystem: 'PyPI',
            installed_version: '8.1.7',
            canonical_version: '8.1.7',
            created_at: '2026-12-19T12:00:00Z',
            updated_at: '2026-12-19T12:00:00Z',
            latest_scan: null,
          },
          201,
        )
      }
      return jsonResponse({}, 404)
    })

    renderAt('/dependencies')

    await waitFor(() => {
      expect(screen.getByText('pillow')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Register dependency' }))
    fireEvent.change(screen.getByLabelText('Package name'), { target: { value: 'Click' } })
    fireEvent.change(screen.getByLabelText('Installed version'), { target: { value: '8.1.7' } })
    fireEvent.click(screen.getAllByRole('button', { name: 'Register dependency' })[1])

    await waitFor(() => {
      expect(screen.getByText(/Registered Click \(8.1.7\)/)).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: 'Scan now' })).toBeInTheDocument()
  })

  it('displays Dependency Details, preserves Unknown severity, and triggers scan', async () => {
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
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

  it('shows unknown security state honestly when PyPI failed and OSV returned empty', async () => {
    const unknownScan = {
      ...scanDetailComplete,
      status: 'partial',
      metadata: null,
      vulnerabilities: [],
      repository_health: null,
      provider_statuses: [
        { provider: 'pypi', status: 'not_found', http_status_code: 404, error_message: 'not found', fetched_at: '2026-12-19T12:00:01Z' },
        { provider: 'osv', status: 'success', http_status_code: 200, error_message: null, fetched_at: '2026-12-19T12:00:01Z' },
        { provider: 'github', status: 'not_applicable', http_status_code: null, error_message: 'no repo', fetched_at: null },
      ],
      health_indicators: {
        security: 'unknown',
        version_freshness: 'unknown',
        repository_maintenance: 'unknown',
        overall_indicator: 'incomplete_assessment',
        inactivity_threshold_days: 365,
        vulnerability_count: null,
      },
    }

    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/dependencies/dep-missing')) {
        return jsonResponse({ ...depListPayload.items[0], id: 'dep-missing', package_name: 'no-such-pkg' })
      }
      if (url.endsWith('/api/dependencies/dep-missing/scans/latest')) return jsonResponse(unknownScan)
      if (url.includes('/api/dependencies/dep-missing/scans?')) {
        return jsonResponse({ items: [unknownScan], total: 1, limit: 5, offset: 0 })
      }
      return jsonResponse({}, 404)
    })

    renderAt('/dependencies/dep-missing')

    await waitFor(() => {
      expect(screen.getByText('Vulnerability assessment is unknown')).toBeInTheDocument()
    })
    expect(screen.getByText('Not found')).toBeInTheDocument()
  })

  it('renders Security, Activity, and Settings pages cleanly', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/health')) return jsonResponse(healthPayload)
      if (url.endsWith('/api/health/ready')) {
        return jsonResponse({ status: 'ready', database: 'connected' })
      }
      if (url.endsWith('/api/workspace/summary')) return jsonResponse(summaryPayload)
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
    expect(screen.getByText(/Temporary development workspace/)).toBeInTheDocument()
  })
})
