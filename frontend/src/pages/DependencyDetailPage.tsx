import {
  AlertCircle,
  ArrowLeft,
  ExternalLink,
  GitFork,
  History,
  Loader2,
  Play,
  ShieldAlert,
  Star,
} from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { EmptyState } from '../components/common/EmptyState'
import { ErrorState } from '../components/common/ErrorState'
import { LoadingState } from '../components/common/LoadingState'
import { Pagination } from '../components/common/Pagination'
import { ProviderStatusCards } from '../components/common/ProviderStatusCards'
import {
  FreshnessBadge,
  MaintenanceBadge,
  OverallBadge,
  ScanStatusBadge,
  SecurityBadge,
  SeverityBadge,
} from '../components/common/StatusBadge'
import { formatDateTime, formatNumber, safeExternalUrl, shortRepoName } from '../lib/format'
import { useAuth } from '../context/AuthContext'
import {
  ApiError,
  fetchDependencyById,
  fetchDependencyScanDetail,
  fetchDependencyScans,
  fetchLatestDependencyScan,
  triggerDependencyScan,
} from '../services/api'
import type { Dependency, ScanDetail, ScanListResponse } from '../types/dependency'

const HISTORY_PAGE_SIZE = 5

export function DependencyDetailPage() {
  const { canMutate } = useAuth()
  const { dependencyId } = useParams<{ dependencyId: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const selectedScanId = searchParams.get('scan')
  const autoScan = searchParams.get('autoscan') === '1'
  const autoScanFired = useRef(false)

  const [dependency, setDependency] = useState<Dependency | null>(null)
  const [scanDetail, setScanDetail] = useState<ScanDetail | null>(null)
  const [history, setHistory] = useState<ScanListResponse | null>(null)
  const [historyOffset, setHistoryOffset] = useState(0)
  const [severityFilter, setSeverityFilter] = useState('ALL')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [scanning, setScanning] = useState(false)
  const [scanFeedback, setScanFeedback] = useState<{
    tone: 'green' | 'amber' | 'red'
    text: string
  } | null>(null)

  const loadData = useCallback(
    async (signal?: AbortSignal) => {
      if (!dependencyId) return
      setLoading(true)
      setError(null)
      try {
        const [depRes, scanRes, histRes] = await Promise.all([
          fetchDependencyById(dependencyId, signal),
          selectedScanId
            ? fetchDependencyScanDetail(dependencyId, selectedScanId, signal)
            : fetchLatestDependencyScan(dependencyId, signal),
          fetchDependencyScans(
            dependencyId,
            { limit: HISTORY_PAGE_SIZE, offset: historyOffset },
            signal,
          ),
        ])
        if (signal?.aborted) return
        setDependency(depRes)
        setScanDetail(scanRes)
        setHistory(histRes)
      } catch (err) {
        if (signal?.aborted) return
        setError(err instanceof Error ? err.message : 'Unable to load dependency details.')
      } finally {
        if (!signal?.aborted) setLoading(false)
      }
    },
    [dependencyId, selectedScanId, historyOffset],
  )

  useEffect(() => {
    const controller = new AbortController()
    void loadData(controller.signal)
    return () => controller.abort()
  }, [loadData])

  const handleRunScan = useCallback(async () => {
    if (!dependencyId || scanning) return
    setScanning(true)
    setScanFeedback(null)

    try {
      const result = await triggerDependencyScan(dependencyId)
      setScanDetail(result)
      if (selectedScanId) {
        const params = new URLSearchParams(searchParams)
        params.delete('scan')
        setSearchParams(params, { replace: true })
      }
      setHistoryOffset(0)
      const histRes = await fetchDependencyScans(dependencyId, {
        limit: HISTORY_PAGE_SIZE,
        offset: 0,
      })
      setHistory(histRes)

      if (result.status === 'completed') {
        setScanFeedback({
          tone: 'green',
          text: 'Scan completed across all applicable providers.',
        })
      } else if (result.status === 'partial') {
        setScanFeedback({
          tone: 'amber',
          text: `Partial scan completed: ${result.error_summary ?? 'one or more providers were unavailable.'}`,
        })
      } else {
        setScanFeedback({
          tone: 'red',
          text: `Scan failed: ${result.error_summary ?? 'providers could not be reached.'}`,
        })
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setScanFeedback({
          tone: 'amber',
          text: 'A scan is already in progress for this dependency. Please wait for it to finish.',
        })
      } else {
        setScanFeedback({
          tone: 'red',
          text: err instanceof Error ? err.message : 'Failed to run scan.',
        })
      }
    } finally {
      setScanning(false)
    }
  }, [dependencyId, scanning, selectedScanId, searchParams, setSearchParams])

  useEffect(() => {
    if (autoScan && !loading && dependency && !autoScanFired.current) {
      autoScanFired.current = true
      const params = new URLSearchParams(searchParams)
      params.delete('autoscan')
      setSearchParams(params, { replace: true })
      void handleRunScan()
    }
  }, [autoScan, loading, dependency, searchParams, setSearchParams, handleRunScan])

  if (loading) {
    return <LoadingState message="Loading dependency details…" />
  }

  if (error || !dependency) {
    return (
      <div className="space-y-4">
        <Link
          to="/dependencies"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Dependencies
        </Link>
        <ErrorState
          title="Unable to load dependency"
          message={error ?? 'Dependency not found.'}
          onRetry={() => void loadData()}
        />
      </div>
    )
  }

  const repoUrl = safeExternalUrl(
    scanDetail?.repository_health?.repository_url ??
      scanDetail?.metadata?.source_repository_url,
  )
  const indicators = scanDetail?.health_indicators
  const allVulns = scanDetail?.vulnerabilities ?? []
  const filteredVulns =
    severityFilter === 'ALL'
      ? allVulns
      : allVulns.filter((v) => {
          const sev = v.severity?.trim().toUpperCase()
          return severityFilter === 'UNKNOWN' ? !sev : sev === severityFilter
        })

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <Link
          to="/dependencies"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Dependencies
        </Link>
        {selectedScanId && (
          <button
            type="button"
            onClick={() => {
              const params = new URLSearchParams(searchParams)
              params.delete('scan')
              setSearchParams(params)
            }}
            className="text-xs font-medium text-blue-700 hover:underline"
          >
            Viewing historical scan — jump to latest
          </button>
        )}
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl font-semibold tracking-tight text-slate-900">
                {dependency.package_name}
              </h2>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700">
                {dependency.installed_version}
              </span>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                {dependency.ecosystem}
              </span>
              <OverallBadge status={indicators?.overall_indicator} />
            </div>
            <p className="max-w-2xl text-sm text-slate-600">
              {scanDetail?.metadata?.description ??
                'No PyPI description available yet. Run a scan to fetch upstream package metadata.'}
            </p>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-500">
              <span>
                Normalized: <code className="text-slate-700">{dependency.normalized_package_name}</code> @{' '}
                <code className="text-slate-700">{dependency.canonical_version}</code>
              </span>
              <span>
                Last scan:{' '}
                <strong className="font-medium text-slate-700">
                  {scanDetail
                    ? formatDateTime(scanDetail.completed_at ?? scanDetail.started_at)
                    : 'Never scanned'}
                </strong>
              </span>
              {repoUrl && (
                <a
                  href={repoUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-blue-700 hover:underline"
                >
                  {shortRepoName(repoUrl)}
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
              )}
            </div>
          </div>

          {canMutate && (
            <button
              type="button"
              disabled={scanning}
              onClick={() => void handleRunScan()}
              className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {scanning ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-4 w-4" aria-hidden="true" />
              )}
              {scanning ? 'Scanning providers…' : 'Run scan'}
            </button>
          )}
        </div>

        {scanFeedback && (
          <div
            role={scanFeedback.tone === 'red' ? 'alert' : 'status'}
            className={`mt-4 flex items-start gap-2 rounded-lg border p-3 text-xs ${
              scanFeedback.tone === 'green'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : scanFeedback.tone === 'amber'
                  ? 'border-amber-200 bg-amber-50 text-amber-800'
                  : 'border-red-200 bg-red-50 text-red-800'
            }`}
          >
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{scanFeedback.text}</span>
          </div>
        )}
      </section>

      <section className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">Provider request status</h3>
        <ProviderStatusCards statuses={scanDetail?.provider_statuses ?? null} />
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">Security</h3>
            <SecurityBadge
              status={indicators?.security}
              count={indicators?.vulnerability_count}
            />
          </div>
          <p className="mt-3 text-2xl font-semibold text-slate-900">
            {indicators?.vulnerability_count === null || indicators?.vulnerability_count === undefined
              ? 'Unknown'
              : indicators.vulnerability_count}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {indicators?.security === 'unknown'
              ? 'Security status could not be established (never scanned, OSV failed, or PyPI could not confirm package existence).'
              : indicators?.security === 'no_known_vulnerabilities'
                ? 'No advisories reported by OSV.dev. Absence of reported advisories does not guarantee security.'
                : 'Known advisories reported for the installed version by OSV.dev.'}
          </p>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">Version freshness</h3>
            <FreshnessBadge status={indicators?.version_freshness} />
          </div>
          <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-lg bg-slate-50 p-2.5">
              <dt className="text-slate-500">Installed</dt>
              <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                {dependency.installed_version}
              </dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-2.5">
              <dt className="text-slate-500">Latest on PyPI</dt>
              <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                {scanDetail?.metadata?.latest_version ?? 'Unknown'}
              </dd>
            </div>
          </dl>
          <p className="mt-2 text-xs text-slate-500">
            Latest release date: {formatDateTime(scanDetail?.metadata?.latest_release_date)}
          </p>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">Repository maintenance</h3>
            <MaintenanceBadge status={indicators?.repository_maintenance} />
          </div>
          {scanDetail?.repository_health ? (
            <div className="mt-3 space-y-2 text-xs text-slate-600">
              <div className="grid grid-cols-3 gap-2">
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="flex items-center gap-1 text-slate-500">
                    <Star className="h-3 w-3" aria-hidden="true" /> Stars
                  </div>
                  <div className="mt-0.5 font-semibold text-slate-900">
                    {formatNumber(scanDetail.repository_health.stars)}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="flex items-center gap-1 text-slate-500">
                    <GitFork className="h-3 w-3" aria-hidden="true" /> Forks
                  </div>
                  <div className="mt-0.5 font-semibold text-slate-900">
                    {formatNumber(scanDetail.repository_health.forks)}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="text-slate-500">Issues</div>
                  <div className="mt-0.5 font-semibold text-slate-900">
                    {formatNumber(scanDetail.repository_health.open_issues)}
                  </div>
                </div>
              </div>
              <p>Last push: {formatDateTime(scanDetail.repository_health.last_pushed_at)}</p>
              <p>
                Archived:{' '}
                <strong className="font-medium text-slate-800">
                  {scanDetail.repository_health.archived === null
                    ? 'Unknown'
                    : scanDetail.repository_health.archived
                      ? 'Yes'
                      : 'No'}
                </strong>
              </p>
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">
              Upstream GitHub maintenance data is unavailable or not applicable for this package.
              Missing repository metadata does not mean a package is abandoned.
            </p>
          )}
        </section>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-col gap-3 border-b border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Known vulnerabilities ({allVulns.length})
            </h3>
            <p className="text-xs text-slate-500">
              Unknown severity is preserved as Unknown — no scores or labels are invented.
            </p>
          </div>
          {allVulns.length > 0 && (
            <select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              aria-label="Filter vulnerabilities by severity"
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-700"
            >
              <option value="ALL">All severities</option>
              <option value="CRITICAL">Critical</option>
              <option value="HIGH">High</option>
              <option value="MODERATE">Moderate</option>
              <option value="LOW">Low</option>
              <option value="UNKNOWN">Unknown</option>
            </select>
          )}
        </div>

        {!scanDetail ? (
          <div className="p-6">
            <EmptyState
              icon={ShieldAlert}
              title="No scan results yet"
              description="Run a scan to query OSV.dev for known vulnerabilities affecting this installed version."
            />
          </div>
        ) : indicators?.security === 'unknown' ? (
          <div className="p-6">
            <EmptyState
              icon={ShieldAlert}
              title="Vulnerability assessment is unknown"
              description="OSV.dev lookup failed or PyPI could not confirm package existence. This result is NOT treated as clean."
            />
          </div>
        ) : filteredVulns.length === 0 ? (
          <div className="p-6 text-sm text-slate-600">
            {allVulns.length === 0
              ? 'OSV.dev reported no known vulnerabilities for this version. This does not guarantee the package is free of security issues.'
              : 'No vulnerabilities match the selected severity filter.'}
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {filteredVulns.map((vuln) => {
              const firstSafeRef = vuln.references
                .map((r) => (typeof r.url === 'string' ? safeExternalUrl(r.url) : null))
                .find((u): u is string => Boolean(u))
              return (
                <div key={vuln.id} className="space-y-1.5 px-5 py-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <code className="text-sm font-semibold text-slate-900">
                        {vuln.advisory_id}
                      </code>
                      <SeverityBadge severity={vuln.severity} />
                    </div>
                    {firstSafeRef && (
                      <a
                        href={firstSafeRef}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                      >
                        Advisory
                        <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    )}
                  </div>
                  <p className="text-sm text-slate-600">
                    {vuln.summary ?? 'No summary provided by OSV.dev.'}
                  </p>
                  {vuln.affected_ranges.length > 0 && (
                    <p className="text-xs text-slate-500">
                      Affected range types:{' '}
                      {vuln.affected_ranges
                        .map((r) => (typeof r.type === 'string' ? r.type : 'UNKNOWN'))
                        .join(', ')}
                    </p>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white">
        <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-4">
          <History className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-slate-900">Scan history</h3>
        </div>
        {!history || history.items.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">No scans recorded for this dependency yet.</div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[540px] text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-5 py-2.5">Started</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Notes</th>
                    <th className="px-5 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {history.items.map((item) => (
                    <tr
                      key={item.id}
                      className={scanDetail?.id === item.id ? 'bg-blue-50/60' : 'hover:bg-slate-50'}
                    >
                      <td className="px-5 py-2.5 text-xs text-slate-700">
                        {formatDateTime(item.started_at)}
                      </td>
                      <td className="px-4 py-2.5">
                        <ScanStatusBadge status={item.status} />
                      </td>
                      <td className="px-4 py-2.5 text-xs text-slate-500">
                        {item.error_summary ?? '—'}
                      </td>
                      <td className="px-5 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => {
                            const params = new URLSearchParams(searchParams)
                            params.set('scan', item.id)
                            setSearchParams(params)
                          }}
                          className="text-xs font-medium text-blue-700 hover:underline"
                        >
                          View
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              total={history.total}
              limit={history.limit}
              offset={history.offset}
              onChange={setHistoryOffset}
            />
          </>
        )}
      </section>
    </div>
  )
}
