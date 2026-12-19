import { type ReactNode, useState } from 'react'
import { useLocation } from 'react-router-dom'
import type { ConnectionState } from '../../types/health'
import { Header } from './Header'
import { Sidebar } from './Sidebar'

interface AppLayoutProps {
  connectionState: ConnectionState
  onRetryConnection: () => void
  workspaceLabel: string
  children: ReactNode
}

function resolvePageMeta(pathname: string): { title: string; subtitle: string } {
  if (pathname === '/') {
    return {
      title: 'Overview',
      subtitle: 'Workspace health, vulnerabilities, and recent scan activity.',
    }
  }
  if (pathname.startsWith('/dependencies/')) {
    return {
      title: 'Dependency Details',
      subtitle: 'Provider statuses, advisories, repository health, and scan history.',
    }
  }
  if (pathname.startsWith('/dependencies')) {
    return {
      title: 'Dependencies',
      subtitle: 'Register, search, filter, and scan monitored Python packages.',
    }
  }
  if (pathname.startsWith('/security')) {
    return {
      title: 'Security',
      subtitle: 'Known advisories from each dependency’s latest scan.',
    }
  }
  if (pathname.startsWith('/activity')) {
    return {
      title: 'Activity',
      subtitle: 'Historical dependency scan runs and provider outcomes.',
    }
  }
  if (pathname.startsWith('/settings')) {
    return {
      title: 'Settings',
      subtitle: 'Workspace context, platform readiness, and V1 scope.',
    }
  }
  return { title: 'UPkeep', subtitle: 'Open-source dependency monitoring platform.' }
}

export function AppLayout({
  connectionState,
  onRetryConnection,
  workspaceLabel,
  children,
}: AppLayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  const { title, subtitle } = resolvePageMeta(location.pathname)

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        workspaceLabel={workspaceLabel}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          title={title}
          subtitle={subtitle}
          connectionState={connectionState}
          onRetryConnection={onRetryConnection}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
          {children}
        </main>
      </div>
    </div>
  )
}
