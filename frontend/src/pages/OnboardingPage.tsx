import { AlertCircle, Building2, Loader2, LogOut } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { createOrganization } from '../services/api'

export function OnboardingPage() {
  const { user, refreshAuth, logout } = useAuth()
  const [organizationName, setOrganizationName] = useState('')
  const [teamName, setTeamName] = useState('Core Platform')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (submitting) return
    setSubmitting(true)
    setError(null)
    try {
      await createOrganization({
        organization_name: organizationName.trim(),
        team_name: teamName.trim(),
      })
      await refreshAuth()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create organization.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-blue-600">
              <Building2 className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-lg font-semibold text-slate-900">Create your workspace</h1>
              <p className="text-xs text-slate-500">
                Signed in as {user?.email}. You will become the organization Admin.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void logout()}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            Sign out
          </button>
        </div>

        <p className="mt-5 text-sm text-slate-600">
          You don’t belong to an organization yet. Create one below, or ask an existing
          administrator to add <strong>{user?.email}</strong> to their organization.
        </p>

        {error && (
          <div
            role="alert"
            className="mt-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800"
          >
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
          <div>
            <label htmlFor="org-name" className="block text-xs font-medium text-slate-700">
              Organization name
            </label>
            <input
              id="org-name"
              type="text"
              required
              minLength={2}
              value={organizationName}
              onChange={(e) => setOrganizationName(e.target.value)}
              placeholder="Acme Engineering"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>
          <div>
            <label htmlFor="team-name" className="block text-xs font-medium text-slate-700">
              Initial team name
            </label>
            <input
              id="team-name"
              type="text"
              required
              minLength={2}
              value={teamName}
              onChange={(e) => setTeamName(e.target.value)}
              placeholder="Core Platform"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
          >
            {submitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            Create organization
          </button>
        </form>
      </div>
    </div>
  )
}
