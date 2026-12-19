import { AlertCircle, Loader2, Package, Play, Plus, Search } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { EmptyState } from '../components/common/EmptyState'
import { ErrorState } from '../components/common/ErrorState'
import { LoadingState } from '../components/common/LoadingState'
import { Pagination } from '../components/common/Pagination'
import {
  FreshnessBadge,
  MaintenanceBadge,
  SecurityBadge,
} from '../components/common/StatusBadge'
import { RegisterDependencyModal } from '../components/dependencies/RegisterDependencyModal'
import { useAuth } from '../context/AuthContext'
import { useApiResource } from '../hooks/useApiResource'
import { formatDateTime } from '../lib/format'
import { ApiError, fetchDependencies, triggerDependencyScan } from '../services/api'
import type { Dependency } from '../types/dependency'

const PAGE_SIZE = 10

const STATUS_OPTIONS = [
  { value: 'all', label: 'All statuses' },
  { value: 'vulnerable', label: 'Vulnerable' },
  { value: 'update_available', label: 'Update available' },
  { value: 'incomplete', label: 'Incomplete assessment' },
  { value: 'never_scanned', label: 'Never scanned' },
  { value: 'monitor', label: 'Monitor' },
  { value: 'healthy', label: 'Healthy' },
]

export function DependenciesPage() {
  const navigate = useNavigate()
  const { canMutate } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [searchInput, setSearchInput] = useState(searchParams.get('search') ?? '')
  const [offset, setOffset] = useState(0)
  const [modalOpen, setModalOpen] = useState(false)
  const [scanningId, setScanningId] = useState<string | null>(null)
  const [actionMessage, setActionMessage] = useState<{
    tone: 'green' | 'amber' | 'red'
    text: string
  } | null>(null)

  const statusFilter = searchParams.get('status') ?? 'all'
  const searchQuery = searchParams.get('search') ?? ''

  const { data, loading, error, reload } = useApiResource(
    (signal) =>
      fetchDependencies(
        {
          limit: PAGE_SIZE,
          offset,
          search: searchQuery,
          status: statusFilter,
        },
        signal,
      ),
    [offset, searchQuery, statusFilter],
  )

  function updateFilter(next: { search?: string; status?: string }) {
    const params = new URLSearchParams(searchParams)
    if (next.search !== undefined) {
      if (next.search.trim()) params.set('search', next.search.trim())
      else params.delete('search')
    }
    if (next.status !== undefined) {
      if (next.status && next.status !== 'all') params.set('status', next.status)
      else params.delete('status')
    }
    setOffset(0)
    setSearchParams(params)
  }

  async function handleRunScan(dep: Dependency) {
    if (scanningId) {
      return
    }
    setScanningId(dep.id)
    setActionMessage(null)

    try {
      const scan = await triggerDependencyScan(dep.id)
      if (scan.status === 'completed') {
        setActionMessage({
          tone: 'green',
          text: `Scan completed for ${dep.package_name} (${dep.installed_version}).`,
        })
      } else if (scan.status === 'partial') {
        setActionMessage({
          tone: 'amber',
          text: `Partial scan for ${dep.package_name}: some provider data was unavailable. Open details to inspect.`,
        })
      } else {
        setActionMessage({
          tone: 'red',
          text: `Scan failed for ${dep.package_name}: ${scan.error_summary ?? 'providers unavailable.'}`,
        })
      }
      reload()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setActionMessage({
          tone: 'amber',
          text: `A scan is already running for ${dep.package_name}.`,
        })
      } else {
        setActionMessage({
          tone: 'red',
          text: err instanceof Error ? err.message : 'Unable to trigger dependency scan.',
        })
      }
    } finally {
      setScanningId(null)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-1 flex-col gap-2 sm:flex-row sm:items-center">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              updateFilter({ search: searchInput })
            }}
            className="relative flex-1 sm:max-w-xs"
          >
            <Search
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value)
                if (e.target.value === '') updateFilter({ search: '' })
              }}
              placeholder="Search packages…"
              aria-label="Search packages"
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </form>

          <select
            value={statusFilter}
            onChange={(e) => updateFilter({ status: e.target.value })}
            aria-label="Filter by status"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
          >
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {canMutate ? (
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Register dependency
          </button>
        ) : (
          <span className="inline-flex shrink-0 items-center rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-500">
            Read-only access
          </span>
        )}
      </div>

      {actionMessage && (
        <div
          role={actionMessage.tone === 'red' ? 'alert' : 'status'}
          className={`flex items-center gap-2 rounded-lg border px-4 py-3 text-xs font-medium ${
            actionMessage.tone === 'green'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
              : actionMessage.tone === 'amber'
                ? 'border-amber-200 bg-amber-50 text-amber-800'
                : 'border-red-200 bg-red-50 text-red-800'
          }`}
        >
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionMessage.text}</span>
        </div>
      )}

      {loading && <LoadingState message="Loading dependencies…" />}

      {!loading && error && (
        <ErrorState title="Unable to load dependencies" message={error} onRetry={reload} />
      )}

      {!loading && !error && data && data.items.length === 0 && (
        <EmptyState
          icon={Package}
          title={
            searchQuery || statusFilter !== 'all'
              ? 'No matching dependencies'
              : 'No dependencies registered yet'
          }
          description={
            searchQuery || statusFilter !== 'all'
              ? 'Adjust your search term or status filter to view registered packages.'
              : 'Register your first Python package to inspect latest releases, OSV advisories, and GitHub maintenance signals.'
          }
          action={
            searchQuery || statusFilter !== 'all' ? (
              <button
                type="button"
                onClick={() => {
                  setSearchInput('')
                  updateFilter({ search: '', status: 'all' })
                }}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Clear filters
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Register first dependency
              </button>
            )
          }
        />
      )}

      {!loading && !error && data && data.items.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-5 py-3">Package</th>
                  <th className="px-3 py-3">Installed</th>
                  <th className="px-3 py-3">Latest</th>
                  <th className="px-3 py-3">Security</th>
                  <th className="px-3 py-3">Freshness</th>
                  <th className="px-3 py-3">Maintenance</th>
                  <th className="px-3 py-3">Last scan</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((dep) => {
                  const s = dep.latest_scan
                  const isScanning = scanningId === dep.id
                  return (
                    <tr key={dep.id} className="hover:bg-slate-50">
                      <td className="px-5 py-3">
                        <Link
                          to={`/dependencies/${dep.id}`}
                          className="font-medium text-slate-900 hover:text-blue-700"
                        >
                          {dep.package_name}
                        </Link>
                        <div className="text-[11px] text-slate-500">{dep.ecosystem}</div>
                      </td>
                      <td className="px-3 py-3 font-mono text-xs text-slate-700">
                        {dep.installed_version}
                      </td>
                      <td className="px-3 py-3 font-mono text-xs text-slate-700">
                        {s?.latest_version ?? (
                          <span className="font-sans text-slate-400">Unknown</span>
                        )}
                      </td>
                      <td className="px-3 py-3">
                        <SecurityBadge
                          status={s?.security}
                          count={s?.vulnerability_count}
                        />
                      </td>
                      <td className="px-3 py-3">
                        <FreshnessBadge status={s?.version_freshness} />
                      </td>
                      <td className="px-3 py-3">
                        <MaintenanceBadge status={s?.repository_maintenance} />
                      </td>
                      <td className="px-3 py-3 text-xs text-slate-600">
                        {s ? formatDateTime(s.completed_at ?? s.started_at) : 'Never'}
                      </td>
                      <td className="px-5 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          {canMutate && (
                            <button
                              type="button"
                              disabled={Boolean(scanningId)}
                              onClick={() => void handleRunScan(dep)}
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              {isScanning ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                              ) : (
                                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                              )}
                              {isScanning ? 'Scanning…' : 'Scan'}
                            </button>
                          )}
                          <Link
                            to={`/dependencies/${dep.id}`}
                            className="rounded-lg px-2 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-50"
                          >
                            Details
                          </Link>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <Pagination
            total={data.total}
            limit={data.limit}
            offset={data.offset}
            onChange={setOffset}
          />
        </div>
      )}

      <RegisterDependencyModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onRegistered={() => reload()}
        onScanNow={(dep) => {
          navigate(`/dependencies/${dep.id}?autoscan=1`)
        }}
      />
    </div>
  )
}
