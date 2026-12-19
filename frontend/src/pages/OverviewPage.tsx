import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  HelpCircle,
  Package,
  PackagePlus,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { EmptyState } from '../components/common/EmptyState'
import { ErrorState } from '../components/common/ErrorState'
import { LoadingState } from '../components/common/LoadingState'
import { MetricCard } from '../components/common/MetricCard'
import { ProviderStatusBadge, ScanStatusBadge } from '../components/common/StatusBadge'
import { useApiResource } from '../hooks/useApiResource'
import { formatDateTime, formatDuration } from '../lib/format'
import { fetchWorkspaceSummary } from '../services/api'

interface OverviewPageProps {
  onWorkspaceLabel?: (label: string) => void
}

export function OverviewPage({ onWorkspaceLabel }: OverviewPageProps) {
  const { data, loading, error, reload } = useApiResource(
    (signal) => fetchWorkspaceSummary(signal),
    [],
  )

  useEffect(() => {
    if (data && onWorkspaceLabel) {
      onWorkspaceLabel(`${data.organization_name} / ${data.team_name}`)
    }
  }, [data, onWorkspaceLabel])

  if (loading) {
    return <LoadingState message="Loading workspace overview…" />
  }

  if (error || !data) {
    return (
      <ErrorState
        title="Unable to load workspace summary"
        message={error ?? 'Backend summary endpoint did not return data.'}
        onRetry={reload}
      />
    )
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Total monitored"
          value={data.total_dependencies}
          hint="Registered PyPI packages"
          icon={Package}
          to="/dependencies"
        />
        <MetricCard
          label="Requiring attention"
          value={data.requiring_attention}
          hint="Latest scan flagged vulnerabilities"
          icon={AlertTriangle}
          tone={data.requiring_attention > 0 ? 'red' : 'default'}
          to="/dependencies?status=vulnerable"
        />
        <MetricCard
          label="With vulnerabilities"
          value={data.with_known_vulnerabilities}
          hint="Confirmed via OSV.dev"
          icon={ShieldAlert}
          tone={data.with_known_vulnerabilities > 0 ? 'red' : 'default'}
          to="/security"
        />
        <MetricCard
          label="Updates available"
          value={data.updates_available}
          hint="PEP 440 newer version on PyPI"
          icon={Clock}
          tone={data.updates_available > 0 ? 'amber' : 'default'}
          to="/dependencies?status=update_available"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Incomplete assessments"
          value={data.incomplete_assessments}
          hint="Missing or failed provider data"
          icon={HelpCircle}
          tone={data.incomplete_assessments > 0 ? 'amber' : 'default'}
          to="/dependencies?status=incomplete"
        />
        <MetricCard
          label="Never scanned"
          value={data.never_scanned}
          hint="Registered, awaiting first scan"
          icon={PackagePlus}
          to="/dependencies?status=never_scanned"
        />
        <MetricCard
          label="Verified no known vulns"
          value={data.osv_clean_verified}
          hint="PyPI & OSV succeeded, 0 reported"
          icon={ShieldCheck}
          tone="green"
        />
        <MetricCard
          label="Healthy overall"
          value={data.healthy_dependencies}
          hint="Complete, current & active"
          icon={CheckCircle2}
          tone="green"
          to="/dependencies?status=healthy"
        />
      </div>

      <section className="rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-col gap-2 border-b border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Recent scan activity</h2>
            <p className="text-xs text-slate-500">
              Latest scans across {data.organization_name} / {data.team_name}
            </p>
          </div>
          <Link
            to="/activity"
            className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:text-blue-800"
          >
            View all activity
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {data.recent_scans.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={Package}
              title={
                data.total_dependencies === 0
                  ? 'No dependencies registered yet'
                  : 'No scans have been executed yet'
              }
              description={
                data.total_dependencies === 0
                  ? 'Register your first Python package to start tracking metadata, advisories, and upstream repository health.'
                  : 'Open the Dependencies page and run a scan to collect real PyPI, OSV.dev, and GitHub data.'
              }
              action={
                <Link
                  to="/dependencies"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
                >
                  Go to Dependencies
                </Link>
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-5 py-3">Dependency</th>
                  <th className="px-4 py-3">Scan status</th>
                  <th className="px-4 py-3">Providers</th>
                  <th className="px-4 py-3">Duration</th>
                  <th className="px-4 py-3">Started</th>
                  <th className="px-5 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_scans.map((scan) => (
                  <tr key={scan.scan_id} className="hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <Link
                        to={`/dependencies/${scan.dependency_id}?scan=${scan.scan_id}`}
                        className="font-medium text-slate-900 hover:text-blue-700"
                      >
                        {scan.package_name}
                      </Link>
                      <span className="ml-2 text-xs text-slate-500">{scan.installed_version}</span>
                    </td>
                    <td className="px-4 py-3">
                      <ScanStatusBadge status={scan.status} />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        {scan.provider_statuses.map((p) => (
                          <span key={p.provider} className="inline-flex items-center gap-1">
                            <span className="text-[11px] uppercase text-slate-400">
                              {p.provider}
                            </span>
                            <ProviderStatusBadge status={p.status} />
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {formatDuration(scan.duration_ms)}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {formatDateTime(scan.started_at)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        to={`/dependencies/${scan.dependency_id}?scan=${scan.scan_id}`}
                        className="text-xs font-medium text-blue-700 hover:underline"
                      >
                        Open
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="rounded-xl border border-slate-200 bg-slate-50 px-5 py-4 text-xs text-slate-600">
        <strong className="font-semibold text-slate-800">Assessment note:</strong> Health indicators
        are transparent heuristic prioritization signals based on PyPI, OSV.dev, and GitHub data —
        not an official security certification. Unknown or unavailable assessments are always shown
        separately from clean zero-vulnerability results.
      </div>
    </div>
  )
}
