import type { ConnectionState } from '../../types/health'
import { StatusIndicator } from '../common/StatusIndicator'

interface HeaderProps {
  connectionState: ConnectionState
}

export function Header({ connectionState }: HeaderProps) {
  return (
    <header className="flex flex-col gap-3 border-b border-slate-200 bg-white px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-slate-900">Overview</h1>
        <p className="text-sm text-slate-500">
          Platform status and workspace readiness for UPkeep V1.
        </p>
      </div>
      <div className="flex items-center gap-2">
        <span className="text-xs font-medium text-slate-500">Backend API</span>
        <StatusIndicator state={connectionState} />
      </div>
    </header>
  )
}
