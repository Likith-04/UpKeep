import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

interface MetricCardProps {
  label: string
  value: number | string
  hint?: string
  icon: LucideIcon
  tone?: 'default' | 'green' | 'amber' | 'red'
  to?: string
}

const ICON_TONE: Record<NonNullable<MetricCardProps['tone']>, string> = {
  default: 'bg-slate-100 text-slate-700',
  green: 'bg-emerald-50 text-emerald-700',
  amber: 'bg-amber-50 text-amber-700',
  red: 'bg-red-50 text-red-700',
}

export function MetricCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = 'default',
  to,
}: MetricCardProps) {
  const body = (
    <div className="flex items-start justify-between gap-3 rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-slate-300">
      <div className="min-w-0">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">{value}</p>
        {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
      </div>
      <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${ICON_TONE[tone]}`}>
        <Icon className="h-4 w-4" aria-hidden="true" />
      </div>
    </div>
  )

  if (to) {
    return (
      <Link to={to} className="block focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:rounded-xl">
        {body}
      </Link>
    )
  }

  return body
}
