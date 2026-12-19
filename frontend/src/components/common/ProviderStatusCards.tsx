import { formatDateTime } from '../../lib/format'
import type { ProviderStatus } from '../../types/dependency'
import { ProviderStatusBadge } from './StatusBadge'

const PROVIDER_LABELS: Record<ProviderStatus['provider'], { title: string; role: string }> = {
  pypi: { title: 'PyPI JSON API', role: 'Package metadata & repo discovery' },
  osv: { title: 'OSV.dev API', role: 'Known security advisories' },
  github: { title: 'GitHub REST API', role: 'Upstream activity & maintenance' },
}

export function ProviderStatusCards({
  statuses,
}: {
  statuses: ProviderStatus[] | null
}) {
  const byProvider = new Map((statuses ?? []).map((s) => [s.provider, s]))

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
      {(['pypi', 'osv', 'github'] as const).map((key) => {
        const entry = byProvider.get(key)
        const meta = PROVIDER_LABELS[key]
        const status = entry?.status ?? 'not_scanned'

        return (
          <div key={key} className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h4 className="text-sm font-semibold text-slate-900">{meta.title}</h4>
                <p className="text-xs text-slate-500">{meta.role}</p>
              </div>
              <ProviderStatusBadge status={status} />
            </div>
            <div className="mt-3 space-y-1 text-xs text-slate-600">
              {entry?.http_status_code !== null && entry?.http_status_code !== undefined && (
                <p>
                  HTTP status:{' '}
                  <span className="font-medium text-slate-900">{entry.http_status_code}</span>
                </p>
              )}
              {entry?.fetched_at && (
                <p>Checked: {formatDateTime(entry.fetched_at)}</p>
              )}
              {entry?.error_message && (
                <p className="mt-1 rounded-md bg-slate-50 px-2 py-1 text-slate-700">
                  {entry.error_message}
                </p>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
