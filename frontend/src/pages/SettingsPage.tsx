import { AlertCircle, Check, Clock, Database, Info, Server, Shield, Users } from 'lucide-react'
import { type FormEvent, useEffect, useState } from 'react'
import { StatusBadge } from '../components/common/StatusBadge'
import { useAuth } from '../context/AuthContext'
import { useApiResource } from '../hooks/useApiResource'
import {
  assignOrgMember,
  createOrgTeam,
  fetchDatabaseReadiness,
  fetchOrgMembers,
  fetchOrgTeams,
  updateOrgSettings,
} from '../services/api'
import type { MemberResponse, Role, TeamSummary } from '../types/auth'
import type { ConnectionState, HealthResponse } from '../types/health'

interface SettingsPageProps {
  connectionState: ConnectionState
  health: HealthResponse | null
}

export function SettingsPage({ connectionState, health }: SettingsPageProps) {
  const { activeWorkspace, isAdmin, refreshAuth } = useAuth()
  const readiness = useApiResource((signal) => fetchDatabaseReadiness(signal), [])

  const [scanInterval, setScanInterval] = useState(
    String(activeWorkspace?.scan_interval_hours ?? 24),
  )
  const [settingsMsg, setSettingsMsg] = useState<{ tone: 'green' | 'red'; text: string } | null>(
    null,
  )
  const [teams, setTeams] = useState<TeamSummary[]>([])
  const [members, setMembers] = useState<MemberResponse[]>([])
  const [newTeamName, setNewTeamName] = useState('')
  const [memberEmail, setMemberEmail] = useState('')
  const [memberRole, setMemberRole] = useState<Role>('member')
  const [memberTeamId, setMemberTeamId] = useState('')
  const [orgMsg, setOrgMsg] = useState<{ tone: 'green' | 'red'; text: string } | null>(null)

  useEffect(() => {
    setScanInterval(String(activeWorkspace?.scan_interval_hours ?? 24))
  }, [activeWorkspace?.scan_interval_hours])

  useEffect(() => {
    if (!activeWorkspace || !isAdmin) return
    const orgId = activeWorkspace.organization_id
    const controller = new AbortController()
    void Promise.all([
      fetchOrgTeams(orgId, controller.signal),
      fetchOrgMembers(orgId, controller.signal),
    ])
      .then(([t, m]) => {
        setTeams(t)
        setMembers(m)
        if (t.length > 0 && !memberTeamId) {
          setMemberTeamId(t[0].id)
        }
      })
      .catch(() => {
        // Non-fatal in settings view
      })
    return () => controller.abort()
  }, [activeWorkspace, isAdmin, memberTeamId])

  async function handleSaveInterval(e: FormEvent) {
    e.preventDefault()
    if (!activeWorkspace || !isAdmin) return
    setSettingsMsg(null)
    try {
      const hours = Number.parseInt(scanInterval, 10)
      if (Number.isNaN(hours) || hours < 1 || hours > 720) {
        setSettingsMsg({ tone: 'red', text: 'Scan interval must be between 1 and 720 hours.' })
        return
      }
      await updateOrgSettings(activeWorkspace.organization_id, hours)
      setSettingsMsg({ tone: 'green', text: `Automated scan interval updated to ${hours}h.` })
      await refreshAuth()
    } catch (err) {
      setSettingsMsg({
        tone: 'red',
        text: err instanceof Error ? err.message : 'Unable to save settings.',
      })
    }
  }

  async function handleCreateTeam(e: FormEvent) {
    e.preventDefault()
    if (!activeWorkspace || !isAdmin || !newTeamName.trim()) return
    setOrgMsg(null)
    try {
      const created = await createOrgTeam(activeWorkspace.organization_id, newTeamName.trim())
      setTeams((prev) => [...prev, created])
      setNewTeamName('')
      setOrgMsg({ tone: 'green', text: `Team "${created.name}" created.` })
      await refreshAuth()
    } catch (err) {
      setOrgMsg({
        tone: 'red',
        text: err instanceof Error ? err.message : 'Unable to create team.',
      })
    }
  }

  async function handleAssignMember(e: FormEvent) {
    e.preventDefault()
    if (!activeWorkspace || !isAdmin || !memberEmail.trim()) return
    setOrgMsg(null)
    try {
      const updated = await assignOrgMember(activeWorkspace.organization_id, {
        email: memberEmail.trim(),
        role: memberRole,
        team_ids: memberTeamId ? [memberTeamId] : [],
      })
      setMembers((prev) => {
        const rest = prev.filter((m) => m.user_id !== updated.user_id)
        return [...rest, updated].sort((a, b) => a.email.localeCompare(b.email))
      })
      setMemberEmail('')
      setOrgMsg({ tone: 'green', text: `Assigned ${updated.email} as ${updated.role}.` })
    } catch (err) {
      setOrgMsg({
        tone: 'red',
        text: err instanceof Error ? err.message : 'Unable to assign member.',
      })
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2.5">
          <Server className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-900">Platform & workspace status</h2>
        </div>

        <dl className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
            <dt className="text-xs text-slate-500">Application</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {health?.application ?? 'UPkeep API'}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
            <dt className="text-xs text-slate-500">API version</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {health?.version ?? 'Unknown'}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
            <dt className="text-xs text-slate-500">Backend liveness</dt>
            <dd className="mt-1.5">
              {connectionState === 'connected' ? (
                <StatusBadge label="Healthy" tone="green" icon="check" />
              ) : connectionState === 'loading' ? (
                <StatusBadge label="Checking" tone="gray" icon="spin" />
              ) : (
                <StatusBadge label="Disconnected" tone="red" icon="error" />
              )}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3.5">
            <dt className="flex items-center gap-1 text-xs text-slate-500">
              <Database className="h-3 w-3" aria-hidden="true" />
              Database readiness
            </dt>
            <dd className="mt-1.5">
              {readiness.loading ? (
                <StatusBadge label="Checking" tone="gray" icon="spin" />
              ) : readiness.data?.status === 'ready' ? (
                <StatusBadge label="Connected" tone="green" icon="check" />
              ) : (
                <StatusBadge label="Unavailable" tone="red" icon="error" />
              )}
            </dd>
          </div>
        </dl>

        {activeWorkspace && (
          <div className="mt-4 rounded-lg border border-blue-200 bg-blue-50 p-3.5 text-xs text-blue-900">
            <strong className="font-semibold">Active workspace:</strong>{' '}
            {activeWorkspace.organization_name} / {activeWorkspace.team_name} (role:{' '}
            <strong className="capitalize">{activeWorkspace.role}</strong>).
          </div>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2.5">
          <Clock className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-900">Automated scan schedule</h2>
        </div>
        <p className="mt-1.5 text-xs text-slate-600">
          Dependencies in this organization are selected for scheduled scans once their latest scan
          exceeds the configured interval.
        </p>

        {isAdmin ? (
          <form onSubmit={(e) => void handleSaveInterval(e)} className="mt-4 flex flex-wrap items-end gap-3">
            <div>
              <label htmlFor="scan-interval" className="block text-xs font-medium text-slate-700">
                Scan interval (hours)
              </label>
              <input
                id="scan-interval"
                type="number"
                min={1}
                max={720}
                value={scanInterval}
                onChange={(e) => setScanInterval(e.target.value)}
                className="mt-1 w-32 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-blue-600 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
            >
              Save interval
            </button>
          </form>
        ) : (
          <p className="mt-3 text-xs text-slate-500">
            Current interval: <strong>{activeWorkspace?.scan_interval_hours ?? 24} hours</strong>.
            Only organization Admins can modify scan schedules.
          </p>
        )}

        {settingsMsg && (
          <div
            className={`mt-3 flex items-center gap-2 rounded-lg border px-3 py-2 text-xs ${
              settingsMsg.tone === 'green'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : 'border-red-200 bg-red-50 text-red-800'
            }`}
          >
            {settingsMsg.tone === 'green' ? (
              <Check className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{settingsMsg.text}</span>
          </div>
        )}
      </section>

      {isAdmin && (
        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <div className="flex items-center gap-2.5">
            <Users className="h-4 w-4 text-slate-500" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-slate-900">Teams & member access</h2>
          </div>

          {orgMsg && (
            <div
              className={`mt-3 flex items-center gap-2 rounded-lg border px-3 py-2 text-xs ${
                orgMsg.tone === 'green'
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : 'border-red-200 bg-red-50 text-red-800'
              }`}
            >
              <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{orgMsg.text}</span>
            </div>
          )}

          <div className="mt-4 grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Create team
              </h3>
              <form onSubmit={(e) => void handleCreateTeam(e)} className="mt-2 flex gap-2">
                <input
                  type="text"
                  value={newTeamName}
                  onChange={(e) => setNewTeamName(e.target.value)}
                  placeholder="Security Engineering"
                  aria-label="New team name"
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-blue-600 focus:outline-none"
                />
                <button
                  type="submit"
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Add team
                </button>
              </form>
              <ul className="mt-3 space-y-1 text-xs text-slate-600">
                {teams.map((t) => (
                  <li key={t.id} className="rounded-md bg-slate-50 px-2.5 py-1.5">
                    {t.name} <span className="text-slate-400">({t.slug})</span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Assign existing user
              </h3>
              <form onSubmit={(e) => void handleAssignMember(e)} className="mt-2 space-y-2">
                <input
                  type="email"
                  required
                  value={memberEmail}
                  onChange={(e) => setMemberEmail(e.target.value)}
                  placeholder="teammate@example.com"
                  aria-label="Member email"
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-blue-600 focus:outline-none"
                />
                <div className="flex gap-2">
                  <select
                    value={memberRole}
                    onChange={(e) => setMemberRole(e.target.value as Role)}
                    aria-label="Member role"
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  >
                    <option value="member">Member (read-only)</option>
                    <option value="manager">Manager (register & scan)</option>
                    <option value="admin">Admin (full org access)</option>
                  </select>
                  <select
                    value={memberTeamId}
                    onChange={(e) => setMemberTeamId(e.target.value)}
                    aria-label="Assign to team"
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  >
                    {teams.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                  <button
                    type="submit"
                    className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
                  >
                    Assign
                  </button>
                </div>
              </form>
              <ul className="mt-3 space-y-1 text-xs text-slate-600">
                {members.map((m) => (
                  <li
                    key={m.user_id}
                    className="flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1.5"
                  >
                    <span className="truncate">{m.email}</span>
                    <span className="ml-2 rounded bg-white px-1.5 py-0.5 text-[10px] font-medium uppercase text-slate-600">
                      {m.role}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2.5">
          <Shield className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-900">External provider integrations</h2>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="rounded-lg border border-slate-200 p-4">
            <h3 className="text-sm font-medium text-slate-900">PyPI JSON API</h3>
            <p className="mt-1 text-xs text-slate-600">
              Fetches latest release metadata and upstream repository URLs using canonical PEP 508
              package names.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 p-4">
            <h3 className="text-sm font-medium text-slate-900">OSV.dev API</h3>
            <p className="mt-1 text-xs text-slate-600">
              Queries known advisories with bounded pagination. Unknown severity stays Unknown — no
              synthetic scores.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 p-4">
            <h3 className="text-sm font-medium text-slate-900">GitHub REST API</h3>
            <p className="mt-1 text-xs text-slate-600">
              Collects stars, forks, open issues, push activity, and archived status via fixed
              api.github.com endpoints. Optional backend token is never exposed here.
            </p>
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2.5">
          <Info className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-900">Security & scope notes</h2>
        </div>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-xs text-slate-600">
          <li>Authentication uses Google OIDC with opaque HttpOnly server-side sessions and CSRF protection.</li>
          <li>Role permissions (Admin, Manager, Member) are enforced by the FastAPI backend on every request.</li>
          <li>Secrets, database URLs, and optional GitHub tokens remain strictly backend-only.</li>
          <li>No reported vulnerabilities does not guarantee a package is free of security issues.</li>
          <li>Non-GitHub repositories report maintenance status as Unknown.</li>
        </ul>
      </section>
    </div>
  )
}
