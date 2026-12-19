import { Menu, RefreshCw } from 'lucide-react'
import type { ConnectionState } from '../../types/health'
import { StatusIndicator } from '../common/StatusIndicator'

interface HeaderProps {
  title: string
  subtitle?: string
  connectionState: ConnectionState
  onRetryConnection: () => void
  onOpenMobileMenu: () => void
}

export function Header({
  title,
  subtitle,
  connectionState,
  onRetryConnection,
  onOpenMobileMenu,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 flex flex-col gap-3 border-b border-slate-200 bg-white px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
      <div className="flex items-start gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="mt-0.5 rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 lg:hidden"
        >
          <Menu className="h-4 w-4" aria-hidden="true" />
        </button>
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-slate-900">{title}</h1>
          {subtitle && <p className="text-sm text-slate-500">{subtitle}</p>}
        </div>
      </div>

      <div className="flex items-center gap-2 self-end sm:self-center">
        <span className="hidden text-xs font-medium text-slate-500 sm:inline">Backend API</span>
        <StatusIndicator state={connectionState} />
        <button
          type="button"
          onClick={onRetryConnection}
          disabled={connectionState === 'loading'}
          aria-label="Check backend connection"
          className="inline-flex items-center justify-center rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${connectionState === 'loading' ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
        </button>
      </div>
    </header>
  )
}
