import { Activity } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { EmptyState } from '../components/common/EmptyState'
import { ErrorState } from '../components/common/ErrorState'
import { LoadingState } from '../components/common/LoadingState'
import { Pagination } from '../components/common/Pagination'
import { ProviderStatusBadge, ScanStatusBadge } from '../components/common/StatusBadge'
import { useApiResource } from '../hooks/useApiResource'
import { formatDateTime, formatDuration } from '../lib/format'
import { fetchWorkspaceActivity } from '../services/api'

const PAGE_SIZE = 15

export function ActivityPage() {
  const [statusFilter, setStatusFilter] = useState('all')
  const [offset, setOffset] = useState(0)

  const { data, loading, error, reload } = useApiResource(
    (signal) =>
      fetchWorkspaceActivity({ limit: PAGE_SIZE, offset, status: statusFilter }, signal),
    [statusFilter, offset],
  )

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-slate-600">
          Immutable scan run timeline for the active development workspace.
        </p>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value)
            setOffset(0)
          }}
          aria-label="Filter activity by scan status"
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
        >
          <option value="all">All statuses</option>
          <option value="completed">Completed</option>
          <option value="partial">Partial</option>
          <option value="failed">Failed</option>
          <option value="running">Running</option>
        </select>
      </div>

      {loading && <LoadingState message="Loading scan activity…" />}
      {!loading && error && (
        <ErrorState title="Unable to load scan activity" message={error} onRetry={reload} />
      )}

      {!loading && !error && data && data.items.length === 0 && (
        <EmptyState
          icon={Activity}
          title="No scan activity yet"
          description="Trigger a dependency scan from the Dependencies page to start building scan history."
        />
      )}

      {!loading && !error && data && data.items.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-5 py-3">Dependency</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Providers</th>
                  <th className="px-4 py-3">Duration</th>
                  <th className="px-4 py-3">Started</th>
                  <th className="px-5 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((item) => (
                  <tr key={item.scan_id} className="hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <Link
                        to={`/dependencies/${item.dependency_id}?scan=${item.scan_id}`}
                        className="font-medium text-slate-900 hover:text-blue-700"
                      >
                        {item.package_name}
                      </Link>
                      <span className="ml-2 font-mono text-xs text-slate-500">
                        {item.installed_version}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <ScanStatusBadge status={item.status} />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        {item.provider_statuses.map((p) => (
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
                      {formatDuration(item.duration_ms)}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {formatDateTime(item.started_at)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        to={`/dependencies/${item.dependency_id}?scan=${item.scan_id}`}
                        className="text-xs font-medium text-blue-700 hover:underline"
                      >
                        View scan
                      </Link>
                    </td>
                  </tr>
                ))}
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
    </div>
  )
}
