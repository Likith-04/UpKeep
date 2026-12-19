import { Database, Info, Server, Shield } from 'lucide-react'
import { StatusBadge } from '../components/common/StatusBadge'
import { useApiResource } from '../hooks/useApiResource'
import { fetchDatabaseReadiness, fetchWorkspaceSummary } from '../services/api'
import type { ConnectionState, HealthResponse } from '../types/health'

interface SettingsPageProps {
  connectionState: ConnectionState
  health: HealthResponse | null
}

export function SettingsPage({ connectionState, health }: SettingsPageProps) {
  const readiness = useApiResource((signal) => fetchDatabaseReadiness(signal), [])
  const summary = useApiResource((signal) => fetchWorkspaceSummary(signal), [])

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2.5">
          <Server className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-900">Platform & workspace status</h2>
        </div>

        <dl className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
            <dt className="text-xs text-slate-500">Application</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {health?.application ?? 'UPkeep API'}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
            <dt className="text-xs text-slate-500">API version</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {health?.version ?? 'Unknown'}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
            <dt className="text-xs text-slate-500">Backend liveness</dt>
            <dd className="mt-1.5">
              {connectionState === 'connected' ? (
                <StatusBadge label="Healthy" tone="green" icon="check" />
              ) : connectionState === 'loading' ? (
                <StatusBadge label="Checking" tone="gray" icon="spin" />
              ) : (
                <StatusBadge label="Disconnected" tone="red" icon="error" />
              )}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
            <dt className="flex items-center gap-1 text-xs text-slate-500">
              <Database className="h-3 w-3" aria-hidden="true" />
              Database readiness
            </dt>
            <dd className="mt-1.5">
              {readiness.loading ? (
                <StatusBadge label="Checking" tone="gray" icon="spin" />
              ) : readiness.data?.status === 'ready' ? (
                <StatusBadge label="Connected" tone="green" icon="check" />
              ) : (
                <StatusBadge label="Unavailable" tone="red" icon="error" />
              )}
            </dd>
          </div>
        </dl>

        {summary.data && (
          <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
            <strong className="font-semibold">Temporary development workspace:</strong>{' '}
            {summary.data.organization_name} / {summary.data.team_name} (environment:{' '}
            <code>{summary.data.environment}</code>). Dependency and scan endpoints fail closed
            with HTTP 403 outside development/test environments. Authentication and RBAC are planned
            for M8.
          </div>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2.5">
          <Shield className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-900">External provider integrations</h2>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="rounded-lg border border-slate-200 p-4">
            <h3 className="text-sm font-medium text-slate-900">PyPI JSON API</h3>
            <p className="mt-1 text-xs text-slate-600">
              Fetches latest release metadata and upstream repository URLs using canonical PEP 508
              package names.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 p-4">
            <h3 className="text-sm font-medium text-slate-900">OSV.dev API</h3>
            <p className="mt-1 text-xs text-slate-600">
              Queries known advisories for the exact installed version. Unknown severity stays
              Unknown — no synthetic scores.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 p-4">
            <h3 className="text-sm font-medium text-slate-900">GitHub REST API</h3>
            <p className="mt-1 text-xs text-slate-600">
              Collects stars, forks, open issues, push activity, and archived status via fixed
              api.github.com endpoints. Optional backend token is never exposed here.
            </p>
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2.5">
          <Info className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-900">Current V1 limitations</h2>
        </div>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-xs text-slate-600">
          <li>No Google OAuth, user accounts, or role-based permissions yet (scheduled for M8).</li>
          <li>Scans execute synchronously when requested; scheduled scans are deferred.</li>
          <li>Secrets, database URLs, and optional GitHub tokens remain strictly backend-only.</li>
          <li>No reported vulnerabilities does not guarantee a package is free of security issues.</li>
          <li>Non-GitHub repositories report maintenance status as Unknown.</li>
        </ul>
      </section>
    </div>
  )
}
