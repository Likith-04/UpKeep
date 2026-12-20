import {
  Activity,
  LayoutDashboard,
  LogOut,
  Package,
  Settings,
  Shield,
  ShieldCheck,
  X,
} from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'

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

const ROLE_LABELS: Record<string, string> = {
  admin: 'Admin',
  manager: 'Manager',
  member: 'Member',
}

export function Sidebar({ workspaceLabel, mobileOpen, onCloseMobile }: SidebarProps) {
  const { user, organizations, activeWorkspace, switchWorkspace, logout } = useAuth()

  const workspaceOptions = organizations.flatMap((org) =>
    org.teams.map((team) => ({
      value: `${org.organization_id}:${team.id}`,
      label: `${org.organization_name} / ${team.name}`,
      orgId: org.organization_id,
      teamId: team.id,
    })),
  )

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

      <div className="space-y-3 border-t border-slate-200 px-5 py-4">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
            Workspace
          </p>
          {workspaceOptions.length > 1 && activeWorkspace ? (
            <select
              aria-label="Select active workspace"
              value={`${activeWorkspace.organization_id}:${activeWorkspace.team_id}`}
              onChange={(e) => {
                const selected = workspaceOptions.find((o) => o.value === e.target.value)
                if (selected) {
                  void switchWorkspace(selected.orgId, selected.teamId)
                }
              }}
              className="mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs font-medium text-slate-700 focus:border-blue-600 focus:outline-none"
            >
              {workspaceOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          ) : (
            <p className="mt-1 truncate text-xs font-medium text-slate-700">{workspaceLabel}</p>
          )}
          {activeWorkspace && (
            <div className="mt-1.5 flex items-center justify-between gap-2">
              <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                Role: {ROLE_LABELS[activeWorkspace.role] ?? activeWorkspace.role}
              </span>
              {!activeWorkspace.is_demo && (
                <NavLink
                  to="/onboarding"
                  onClick={onCloseMobile}
                  className="text-[11px] font-medium text-blue-700 hover:underline"
                >
                  + Join / create
                </NavLink>
              )}
            </div>
          )}
        </div>

        {user && (
          <div className="flex items-center justify-between gap-2 border-t border-slate-100 pt-3">
            <div className="flex min-w-0 items-center gap-2">
              {user.picture_url ? (
                <img
                  src={user.picture_url}
                  alt={user.display_name}
                  referrerPolicy="no-referrer"
                  className="h-7 w-7 shrink-0 rounded-full object-cover"
                />
              ) : (
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-blue-100 text-xs font-semibold text-blue-700">
                  {user.display_name.slice(0, 1).toUpperCase()}
                </div>
              )}
              <div className="min-w-0">
                <p className="truncate text-xs font-medium text-slate-800">{user.display_name}</p>
                <p className="truncate text-[10px] text-slate-500">{user.email}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => void logout()}
              aria-label="Sign out"
              title="Sign out"
              className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        )}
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
