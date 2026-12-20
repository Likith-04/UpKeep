import {
  AlertCircle,
  ArrowLeft,
  Building2,
  Check,
  Clock,
  Copy,
  KeyRound,
  Loader2,
  LogOut,
  RefreshCw,
} from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { createOrganization, redeemJoinCode } from '../services/api'

export function OnboardingPage() {
  const { user, activeWorkspace, refreshAuth, logout } = useAuth()
  const navigate = useNavigate()

  const [organizationName, setOrganizationName] = useState('')
  const [teamName, setTeamName] = useState('Core Platform')
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  const [joinCode, setJoinCode] = useState('')
  const [joining, setJoining] = useState(false)
  const [joinError, setJoinError] = useState<string | null>(null)
  const [joinSuccess, setJoinSuccess] = useState<string | null>(null)

  const [copiedEmail, setCopiedEmail] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [refreshMessage, setRefreshMessage] = useState<string | null>(null)

  async function handleCreateOrg(e: FormEvent) {
    e.preventDefault()
    if (creating) return
    setCreating(true)
    setCreateError(null)
    try {
      await createOrganization({
        organization_name: organizationName.trim(),
        team_name: teamName.trim(),
      })
      await refreshAuth()
      navigate('/')
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : 'Unable to create organization.')
    } finally {
      setCreating(false)
    }
  }

  async function handleJoinWithCode(e: FormEvent) {
    e.preventDefault()
    if (joining || !joinCode.trim()) return
    setJoining(true)
    setJoinError(null)
    setJoinSuccess(null)
    try {
      const result = await redeemJoinCode(joinCode.trim())
      setJoinCode('')
      setJoinSuccess(
        result.already_member
          ? `You already belong to ${result.workspace.organization_name} / ${result.workspace.team_name}.`
          : `Joined ${result.workspace.organization_name} / ${result.workspace.team_name} as Member.`,
      )
      await refreshAuth()
      navigate('/')
    } catch (err) {
      setJoinError(err instanceof Error ? err.message : 'Unable to redeem join code.')
    } finally {
      setJoining(false)
    }
  }

  async function handleCopyEmail() {
    if (!user?.email) return
    try {
      await navigator.clipboard.writeText(user.email)
      setCopiedEmail(true)
      window.setTimeout(() => setCopiedEmail(false), 2000)
    } catch {
      // Clipboard API may be unavailable in restricted contexts.
    }
  }

  async function handleRefreshMembership() {
    setRefreshing(true)
    setRefreshMessage(null)
    try {
      await refreshAuth()
      setRefreshMessage('Membership checked. If an administrator has added you, you will enter automatically.')
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:flex-row sm:items-center sm:justify-between">
          <div>
            {activeWorkspace && (
              <Link
                to="/"
                className="mb-2 inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
              >
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                Back to {activeWorkspace.organization_name} / {activeWorkspace.team_name}
              </Link>
            )}
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              {activeWorkspace ? 'Create or join another workspace' : 'Welcome to UPkeep'}
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Signed in as <strong className="text-slate-900">{user?.display_name}</strong> ({user?.email})
            </p>
          </div>
          <button
            type="button"
            onClick={() => void logout()}
            className="inline-flex items-center gap-1.5 self-start rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            Sign out
          </button>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          {/* Option 1: Create Organization */}
          <section className="flex flex-col rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-blue-600">
                <Building2 className="h-4 w-4" aria-hidden="true" />
              </div>
              <h2 className="text-sm font-semibold text-slate-900">Create an Organization</h2>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              Start a new organization workspace with an initial team. You become its Admin.
            </p>

            {createError && (
              <div
                role="alert"
                className="mt-3 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-800"
              >
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{createError}</span>
              </div>
            )}

            <form onSubmit={(e) => void handleCreateOrg(e)} className="mt-4 flex flex-1 flex-col gap-3">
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
                disabled={creating}
                className="mt-auto inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
              >
                {creating && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                Create organization
              </button>
            </form>
          </section>

          {/* Option 2: Join Organization via code */}
          <section className="flex flex-col rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
                <KeyRound className="h-4 w-4" aria-hidden="true" />
              </div>
              <h2 className="text-sm font-semibold text-slate-900">Join an Organization</h2>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              Enter a team join code shared by an organization Admin. Codes grant{' '}
              <strong>Member</strong> (read-only) access only.
            </p>

            {joinError && (
              <div
                role="alert"
                className="mt-3 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-800"
              >
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{joinError}</span>
              </div>
            )}

            {joinSuccess && (
              <div
                role="status"
                className="mt-3 flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-2.5 text-xs text-emerald-800"
              >
                <Check className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{joinSuccess}</span>
              </div>
            )}

            <form onSubmit={(e) => void handleJoinWithCode(e)} className="mt-4 flex flex-1 flex-col gap-3">
              <div>
                <label htmlFor="join-code" className="block text-xs font-medium text-slate-700">
                  Team join code
                </label>
                <input
                  id="join-code"
                  type="text"
                  required
                  minLength={8}
                  value={joinCode}
                  onChange={(e) => setJoinCode(e.target.value)}
                  placeholder="UPK-XXXXX-XXXXX-XXXXX-XXXXX-XXXXXX"
                  autoComplete="off"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs uppercase tracking-wide focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
              <button
                type="submit"
                disabled={joining}
                className="mt-auto inline-flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                {joining && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                Join organization
              </button>
            </form>
          </section>

          {/* Option 3: Waiting for an Administrator */}
          <section className="flex flex-col rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
                <Clock className="h-4 w-4" aria-hidden="true" />
              </div>
              <h2 className="text-sm font-semibold text-slate-900">Waiting for an Administrator</h2>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              You are signed in but are not currently part of an organization. Share your
              registered email address with your organization administrator so they can add you.
            </p>

            <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                Your registered email
              </p>
              <p className="mt-1 break-all font-mono text-xs font-medium text-slate-800">
                {user?.email}
              </p>
              <button
                type="button"
                onClick={() => void handleCopyEmail()}
                className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                {copiedEmail ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                    Copy email
                  </>
                )}
              </button>
            </div>

            {refreshMessage && (
              <p className="mt-3 text-xs text-slate-500">{refreshMessage}</p>
            )}

            <button
              type="button"
              disabled={refreshing}
              onClick={() => void handleRefreshMembership()}
              className="mt-auto inline-flex w-full items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              <RefreshCw
                className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
              Refresh membership
            </button>
          </section>
        </div>
      </div>
    </div>
  )
}
