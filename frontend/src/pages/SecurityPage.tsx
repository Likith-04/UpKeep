import { ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { EmptyState } from '../components/common/EmptyState'
import { ErrorState } from '../components/common/ErrorState'
import { LoadingState } from '../components/common/LoadingState'
import { Pagination } from '../components/common/Pagination'
import { SeverityBadge } from '../components/common/StatusBadge'
import { useApiResource } from '../hooks/useApiResource'
import { formatDateTime } from '../lib/format'
import { fetchWorkspaceSecurity } from '../services/api'

const PAGE_SIZE = 20

export function SecurityPage() {
  const [severity, setSeverity] = useState('ALL')
  const [offset, setOffset] = useState(0)

  const { data, loading, error, reload } = useApiResource(
    (signal) => fetchWorkspaceSecurity({ limit: PAGE_SIZE, offset, severity }, signal),
    [severity, offset],
  )

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-slate-600">
          Showing advisories from each dependency’s <strong>latest scan only</strong> (stale
          historical findings are excluded).
        </p>
        <select
          value={severity}
          onChange={(e) => {
            setSeverity(e.target.value)
            setOffset(0)
          }}
          aria-label="Filter security findings by severity"
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
        >
          <option value="ALL">All severities</option>
          <option value="CRITICAL">Critical</option>
          <option value="HIGH">High</option>
          <option value="MODERATE">Moderate</option>
          <option value="LOW">Low</option>
          <option value="UNKNOWN">Unknown</option>
        </select>
      </div>

      {loading && <LoadingState message="Loading security findings…" />}
      {!loading && error && (
        <ErrorState title="Unable to load security findings" message={error} onRetry={reload} />
      )}

      {!loading && !error && data && data.items.length === 0 && (
        <EmptyState
          icon={ShieldCheck}
          title="No matching advisories in latest scans"
          description="No vulnerabilities matched this filter. Remember: absence of reported advisories does not guarantee security, and unscanned or failed OSV lookups are tracked on Overview and Dependencies."
        />
      )}

      {!loading && !error && data && data.items.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-5 py-3">Dependency</th>
                  <th className="px-4 py-3">Advisory</th>
                  <th className="px-4 py-3">Severity</th>
                  <th className="px-4 py-3">Summary</th>
                  <th className="px-4 py-3">Scanned</th>
                  <th className="px-5 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <Link
                        to={`/dependencies/${item.dependency_id}`}
                        className="font-medium text-slate-900 hover:text-blue-700"
                      >
                        {item.package_name}
                      </Link>
                      <div className="font-mono text-[11px] text-slate-500">
                        {item.installed_version}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs font-medium text-slate-800">
                      {item.advisory_id}
                    </td>
                    <td className="px-4 py-3">
                      <SeverityBadge severity={item.severity} />
                    </td>
                    <td className="max-w-sm px-4 py-3 text-xs text-slate-600">
                      {item.summary ?? 'No summary provided.'}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {formatDateTime(item.scanned_at)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        to={`/dependencies/${item.dependency_id}?scan=${item.scan_id}`}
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
