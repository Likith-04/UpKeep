import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  Clock,
  HelpCircle,
  Loader2,
  MinusCircle,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react'

type BadgeTone = 'green' | 'amber' | 'red' | 'gray'

interface BadgeProps {
  label: string
  tone: BadgeTone
  icon?: 'check' | 'warn' | 'error' | 'unknown' | 'clock' | 'archive' | 'shield-ok' | 'shield-alert' | 'spin' | 'minus'
}

const TONE_CLASS: Record<BadgeTone, string> = {
  green: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  amber: 'border-amber-200 bg-amber-50 text-amber-800',
  red: 'border-red-200 bg-red-50 text-red-800',
  gray: 'border-slate-200 bg-slate-100 text-slate-700',
}

export function StatusBadge({ label, tone, icon = 'unknown' }: BadgeProps) {
  const Icon =
    icon === 'check'
      ? CheckCircle2
      : icon === 'warn'
        ? AlertTriangle
        : icon === 'error'
          ? XCircle
          : icon === 'clock'
            ? Clock
            : icon === 'archive'
              ? Archive
              : icon === 'shield-ok'
                ? ShieldCheck
                : icon === 'shield-alert'
                  ? ShieldAlert
                  : icon === 'spin'
                    ? Loader2
                    : icon === 'minus'
                      ? MinusCircle
                      : HelpCircle

  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_CLASS[tone]}`}
    >
      <Icon
        className={`h-3.5 w-3.5 shrink-0 ${icon === 'spin' ? 'animate-spin' : ''}`}
        aria-hidden="true"
      />
      <span>{label}</span>
    </span>
  )
}

export function SecurityBadge({
  status,
  count,
}: {
  status: 'vulnerabilities_detected' | 'no_known_vulnerabilities' | 'unknown' | null | undefined
  count?: number | null
}) {
  if (!status || status === 'unknown') {
    return <StatusBadge label="Unknown" tone="gray" icon="unknown" />
  }
  if (status === 'vulnerabilities_detected') {
    const label =
      typeof count === 'number' ? `${count} ${count === 1 ? 'vuln' : 'vulns'}` : 'Vulnerable'
    return <StatusBadge label={label} tone="red" icon="shield-alert" />
  }
  return <StatusBadge label="No known vulns" tone="green" icon="shield-ok" />
}

export function FreshnessBadge({
  status,
}: {
  status: 'up_to_date' | 'update_available' | 'ahead_of_latest' | 'unknown' | null | undefined
}) {
  if (status === 'up_to_date') {
    return <StatusBadge label="Up to date" tone="green" icon="check" />
  }
  if (status === 'update_available') {
    return <StatusBadge label="Update available" tone="amber" icon="warn" />
  }
  if (status === 'ahead_of_latest') {
    return <StatusBadge label="Ahead of latest" tone="gray" icon="clock" />
  }
  return <StatusBadge label="Unknown" tone="gray" icon="unknown" />
}

export function MaintenanceBadge({
  status,
}: {
  status: 'recently_active' | 'inactive' | 'archived' | 'unknown' | null | undefined
}) {
  if (status === 'recently_active') {
    return <StatusBadge label="Recently active" tone="green" icon="check" />
  }
  if (status === 'inactive') {
    return <StatusBadge label="Inactive" tone="amber" icon="clock" />
  }
  if (status === 'archived') {
    return <StatusBadge label="Archived" tone="red" icon="archive" />
  }
  return <StatusBadge label="Unknown" tone="gray" icon="unknown" />
}

export function OverallBadge({
  status,
}: {
  status: 'needs_attention' | 'incomplete_assessment' | 'monitor' | 'healthy' | null | undefined
}) {
  if (status === 'healthy') {
    return <StatusBadge label="Healthy" tone="green" icon="check" />
  }
  if (status === 'monitor') {
    return <StatusBadge label="Monitor" tone="amber" icon="warn" />
  }
  if (status === 'needs_attention') {
    return <StatusBadge label="Needs attention" tone="red" icon="shield-alert" />
  }
  if (status === 'incomplete_assessment') {
    return <StatusBadge label="Incomplete" tone="gray" icon="unknown" />
  }
  return <StatusBadge label="Not scanned" tone="gray" icon="minus" />
}

export function ScanStatusBadge({ status }: { status: string }) {
  if (status === 'completed') {
    return <StatusBadge label="Completed" tone="green" icon="check" />
  }
  if (status === 'partial') {
    return <StatusBadge label="Partial" tone="amber" icon="warn" />
  }
  if (status === 'failed') {
    return <StatusBadge label="Failed" tone="red" icon="error" />
  }
  if (status === 'running' || status === 'pending') {
    return <StatusBadge label="Running" tone="gray" icon="spin" />
  }
  return <StatusBadge label="Unknown" tone="gray" icon="unknown" />
}

export function SeverityBadge({ severity }: { severity: string | null | undefined }) {
  const norm = severity?.trim().toUpperCase()
  if (!norm) {
    return <StatusBadge label="Unknown" tone="gray" icon="unknown" />
  }
  if (norm === 'CRITICAL' || norm === 'HIGH') {
    return <StatusBadge label={norm} tone="red" icon="shield-alert" />
  }
  if (norm === 'MODERATE' || norm === 'MEDIUM') {
    return <StatusBadge label={norm} tone="amber" icon="warn" />
  }
  if (norm === 'LOW') {
    return <StatusBadge label={norm} tone="gray" icon="clock" />
  }
  return <StatusBadge label={norm} tone="gray" icon="unknown" />
}

export function ProviderStatusBadge({ status }: { status: string }) {
  if (status === 'success') {
    return <StatusBadge label="Success" tone="green" icon="check" />
  }
  if (status === 'rate_limited') {
    return <StatusBadge label="Rate limited" tone="amber" icon="clock" />
  }
  if (status === 'not_found') {
    return <StatusBadge label="Not found" tone="red" icon="error" />
  }
  if (status === 'failed') {
    return <StatusBadge label="Failed" tone="red" icon="error" />
  }
  if (status === 'not_applicable') {
    return <StatusBadge label="Not applicable" tone="gray" icon="minus" />
  }
  if (status === 'not_scanned') {
    return <StatusBadge label="Not yet scanned" tone="gray" icon="minus" />
  }
  return <StatusBadge label="Unavailable" tone="gray" icon="unknown" />
}
