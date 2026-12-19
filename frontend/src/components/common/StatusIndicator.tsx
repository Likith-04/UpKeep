import { CheckCircle2, Loader2, XCircle } from 'lucide-react'
import type { ConnectionState } from '../../types/health'

interface StatusIndicatorProps {
  state: ConnectionState
}

const STATUS_STYLES: Record<
  ConnectionState,
  { label: string; badgeClass: string; dotClass: string }
> = {
  loading: {
    label: 'Checking API…',
    badgeClass: 'border-slate-200 bg-slate-100 text-slate-700',
    dotClass: 'text-slate-500',
  },
  connected: {
    label: 'Connected',
    badgeClass: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    dotClass: 'text-emerald-600',
  },
  disconnected: {
    label: 'Disconnected',
    badgeClass: 'border-red-200 bg-red-50 text-red-700',
    dotClass: 'text-red-600',
  },
}

export function StatusIndicator({ state }: StatusIndicatorProps) {
  const config = STATUS_STYLES[state]

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${config.badgeClass}`}
      aria-live="polite"
    >
      {state === 'loading' && (
        <Loader2 className={`h-3.5 w-3.5 animate-spin ${config.dotClass}`} aria-hidden="true" />
      )}
      {state === 'connected' && (
        <CheckCircle2 className={`h-3.5 w-3.5 ${config.dotClass}`} aria-hidden="true" />
      )}
      {state === 'disconnected' && (
        <XCircle className={`h-3.5 w-3.5 ${config.dotClass}`} aria-hidden="true" />
      )}
      {config.label}
    </span>
  )
}
