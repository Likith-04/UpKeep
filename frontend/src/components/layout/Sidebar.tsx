import { Activity, LayoutDashboard, Package, Shield, ShieldCheck } from 'lucide-react'

interface NavItem {
  label: string
  icon: typeof LayoutDashboard
  active: boolean
  disabled?: boolean
}

const NAV_ITEMS: NavItem[] = [
  { label: 'Overview', icon: LayoutDashboard, active: true },
  { label: 'Dependencies', icon: Package, active: false, disabled: true },
  { label: 'Security', icon: Shield, active: false, disabled: true },
  { label: 'Activity', icon: Activity, active: false, disabled: true },
]

export function Sidebar() {
  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-slate-200 bg-white lg:min-h-screen lg:w-64 lg:border-r lg:border-b-0">
      <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-6">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
          <ShieldCheck className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="flex flex-col">
          <span className="text-sm font-semibold tracking-tight text-slate-900">UPkeep</span>
          <span className="text-[11px] text-slate-500">Dependency Hub</span>
        </div>
      </div>

      <nav className="flex flex-row gap-1 overflow-x-auto p-3 lg:flex-1 lg:flex-col lg:p-4" aria-label="Primary navigation">
        {NAV_ITEMS.map(({ label, icon: Icon, active, disabled }) => (
          <button
            key={label}
            type="button"
            disabled={disabled}
            aria-current={active ? 'page' : undefined}
            className={`flex shrink-0 items-center justify-between gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
              active
                ? 'bg-blue-50 text-blue-700'
                : 'cursor-not-allowed text-slate-400'
            }`}
          >
            <span className="flex items-center gap-2.5">
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{label}</span>
            </span>
            {disabled && (
              <span className="hidden rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-500 lg:inline-flex">
                Soon
              </span>
            )}
          </button>
        ))}
      </nav>

      <div className="hidden border-t border-slate-200 px-6 py-4 text-xs text-slate-500 lg:block">
        Milestone M1 · Foundation
      </div>
    </aside>
  )
}
