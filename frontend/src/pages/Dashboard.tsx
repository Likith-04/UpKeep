import { AlertCircle, PackageOpen, RefreshCw, Server } from 'lucide-react'
import { LoadingState } from '../components/common/LoadingState'
import { StatusIndicator } from '../components/common/StatusIndicator'
import { getApiBaseUrl } from '../services/api'
import type { ConnectionState, HealthResponse } from '../types/health'

interface DashboardProps {
  connectionState: ConnectionState
  health: HealthResponse | null
  errorMessage: string | null
  lastCheckedAt: Date | null
  onRetry: () => void
}

function formatTimestamp(timestamp: Date | null): string {
  if (!timestamp) {
    return 'Not yet checked'
  }
  return timestamp.toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'medium',
  })
}

export function Dashboard({
  connectionState,
  health,
  errorMessage,
  lastCheckedAt,
  onRetry,
}: DashboardProps) {
  const isChecking = connectionState === 'loading'

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="text-xl font-semibold tracking-tight text-slate-900">
          Welcome to UPkeep
        </h2>
        <p className="mt-1.5 max-w-2xl text-sm text-slate-600">
          Monitor the health and security of your open-source dependencies from one place.
        </p>
      </section>

      <section
        className="rounded-xl border border-slate-200 bg-white p-6"
        aria-labelledby="backend-connection-heading"
      >
        <div className="flex flex-col gap-4 border-b border-slate-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
              <Server className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h3
                id="backend-connection-heading"
                className="text-sm font-semibold text-slate-900"
              >
                Backend Connection
              </h3>
              <p className="text-xs text-slate-500">
                Endpoint: <code className="rounded bg-slate-100 px-1.5 py-0.5">{getApiBaseUrl()}/api/health</code>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <StatusIndicator state={connectionState} />
            <button
              type="button"
              onClick={onRetry}
              disabled={isChecking}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isChecking ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
              Retry
            </button>
          </div>
        </div>

        {connectionState === 'loading' && (
          <LoadingState message="Connecting to the FastAPI backend…" />
        )}

        {connectionState === 'connected' && health && (
          <dl className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
              <dt className="text-xs font-medium text-slate-500">Service Name</dt>
              <dd className="mt-1 text-sm font-semibold text-slate-900">{health.application}</dd>
            </div>
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
              <dt className="text-xs font-medium text-slate-500">Connection Status</dt>
              <dd className="mt-1 text-sm font-semibold capitalize text-emerald-700">
                {health.status}
              </dd>
            </div>
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
              <dt className="text-xs font-medium text-slate-500">API Version</dt>
              <dd className="mt-1 text-sm font-semibold text-slate-900">{health.version}</dd>
            </div>
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
              <dt className="text-xs font-medium text-slate-500">Last Successful Check</dt>
              <dd className="mt-1 text-sm font-semibold text-slate-900">
                {formatTimestamp(lastCheckedAt)}
              </dd>
            </div>
          </dl>
        )}

        {connectionState === 'disconnected' && (
          <div
            className="mt-5 flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"
            role="alert"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
            <div>
              <p className="font-medium">Unable to connect to the backend API</p>
              <p className="mt-1 text-xs text-red-700">
                {errorMessage ?? 'The backend health endpoint could not be reached.'}
              </p>
            </div>
          </div>
        )}
      </section>

      <section
        className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-10 text-center"
        aria-labelledby="workspace-empty-heading"
      >
        <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-blue-50 text-blue-600">
          <PackageOpen className="h-5 w-5" aria-hidden="true" />
        </div>
        <h3
          id="workspace-empty-heading"
          className="mt-4 text-sm font-semibold text-slate-900"
        >
          Your dependency workspace is being prepared.
        </h3>
        <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
          Dependency registration will be available in the next development milestone.
        </p>
      </section>
    </div>
  )
}
