import type { ReactNode } from 'react'
import type { ConnectionState } from '../../types/health'
import { Header } from './Header'
import { Sidebar } from './Sidebar'

interface AppLayoutProps {
  connectionState: ConnectionState
  children: ReactNode
}

export function AppLayout({ connectionState, children }: AppLayoutProps) {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900 lg:flex-row">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header connectionState={connectionState} />
        <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-8">{children}</main>
      </div>
    </div>
  )
}
