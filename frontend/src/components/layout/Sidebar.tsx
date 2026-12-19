import {
  Activity,
  LayoutDashboard,
  Package,
  Settings,
  Shield,
  ShieldCheck,
  X,
} from 'lucide-react'
import { NavLink } from 'react-router-dom'

const NAV_ITEMS = [
  { label: 'Overview', to: '/', icon: LayoutDashboard, end: true },
  { label: 'Dependencies', to: '/dependencies', icon: Package, end: false },
  { label: 'Security', to: '/security', icon: Shield, end: false },
  { label: 'Activity', to: '/activity', icon: Activity, end: false },
  { label: 'Settings', to: '/settings', icon: Settings, end: false },
]

interface SidebarProps {
  workspaceLabel: string
  mobileOpen: boolean
  onCloseMobile: () => void
}

export function Sidebar({ workspaceLabel, mobileOpen, onCloseMobile }: SidebarProps) {
  const content = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-slate-200 px-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="flex flex-col">
            <span className="text-sm font-semibold tracking-tight text-slate-900">UPkeep</span>
            <span className="text-[11px] text-slate-500">Dependency Hub</span>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <nav className="flex flex-1 flex-col gap-1 p-4" aria-label="Primary navigation">
        {NAV_ITEMS.map(({ label, to, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onCloseMobile}
            className={({ isActive }) =>
              `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-blue-50 text-blue-700'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-200 px-5 py-4">
        <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
          Workspace
        </p>
        <p className="mt-1 truncate text-xs font-medium text-slate-700">{workspaceLabel}</p>
        <p className="mt-0.5 text-[11px] text-slate-500">Development mode</p>
      </div>
    </div>
  )

  return (
    <>
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white lg:sticky lg:top-0 lg:block lg:h-screen">
        {content}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-50 h-full w-64 max-w-[80vw] border-r border-slate-200 bg-white shadow-lg">
            {content}
          </aside>
        </div>
      )}
    </>
  )
}
