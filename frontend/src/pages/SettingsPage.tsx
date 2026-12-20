import {
  AlertCircle,
  Check,
  Clock,
  Copy,
  Database,
  Info,
  KeyRound,
  RefreshCw,
  Server,
  Shield,
  Trash2,
  Users,
} from 'lucide-react'
import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { StatusBadge } from '../components/common/StatusBadge'
import { useAuth } from '../context/AuthContext'
import { useApiResource } from '../hooks/useApiResource'
import { formatDateTime } from '../lib/format'
import {
  assignOrgMember,
  createOrgJoinCode,
  createOrgTeam,
  fetchDatabaseReadiness,
  fetchOrgJoinCodes,
  fetchOrgMembers,
  fetchOrgTeams,
  removeOrgMember,
  replaceOrgJoinCode,
  revokeOrgJoinCode,
  updateOrgMember,
  updateOrgSettings,
} from '../services/api'
import type {
  AssignableRole,
  JoinCodeCreatedResponse,
  JoinCodeResponse,
  MemberResponse,
  TeamSummary,
} from '../types/auth'
import type { ConnectionState, HealthResponse } from '../types/health'

interface SettingsPageProps {
  connectionState: ConnectionState
  health: HealthResponse | null
}

function joinCodeBadgeTone(status: JoinCodeResponse['status']): 'green' | 'amber' | 'red' | 'gray' {
  if (status === 'active') return 'green'
  if (status === 'exhausted') return 'amber'
  if (status === 'revoked') return 'red'
  return 'gray'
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
  const [joinCodes, setJoinCodes] = useState<JoinCodeResponse[]>([])

  const [newTeamName, setNewTeamName] = useState('')
  const [memberEmail, setMemberEmail] = useState('')
  const [memberRole, setMemberRole] = useState<AssignableRole>('member')
  const [memberTeamId, setMemberTeamId] = useState('')
  const [orgMsg, setOrgMsg] = useState<{ tone: 'green' | 'red'; text: string } | null>(null)

  const [codeTeamId, setCodeTeamId] = useState('')
  const [codeExpiryHours, setCodeExpiryHours] = useState('168')
  const [codeMaxUses, setCodeMaxUses] = useState('20')
  const [newlyCreatedCode, setNewlyCreatedCode] = useState<JoinCodeCreatedResponse | null>(null)
  const [copiedCode, setCopiedCode] = useState(false)
  const [codeMsg, setCodeMsg] = useState<{ tone: 'green' | 'red'; text: string } | null>(null)

  const [confirmAction, setConfirmAction] = useState<
    | { kind: 'remove_member'; member: MemberResponse }
    | { kind: 'revoke_code'; code: JoinCodeResponse }
    | { kind: 'replace_code'; code: JoinCodeResponse }
    | null
  >(null)

  useEffect(() => {
    setScanInterval(String(activeWorkspace?.scan_interval_hours ?? 24))
  }, [activeWorkspace?.scan_interval_hours])

  const loadAdminData = useCallback(async (signal?: AbortSignal) => {
    if (!activeWorkspace || !isAdmin) return
    const orgId = activeWorkspace.organization_id
    const [t, m, jc] = await Promise.all([
      fetchOrgTeams(orgId, signal),
      fetchOrgMembers(orgId, signal),
      fetchOrgJoinCodes(orgId, signal),
    ])
    setTeams(t)
    setMembers(m)
    setJoinCodes(jc)
    if (t.length > 0) {
      setMemberTeamId((prev) => prev || t[0].id)
      setCodeTeamId((prev) => prev || t[0].id)
    }
  }, [activeWorkspace, isAdmin])

  useEffect(() => {
    const controller = new AbortController()
    void loadAdminData(controller.signal).catch(() => {
      // Non-fatal on initial load
    })
    return () => controller.abort()
  }, [loadAdminData])

  const teamNameById = new Map(teams.map((t) => [t.id, t.name]))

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

  async function handleAddMember(e: FormEvent) {
    e.preventDefault()
    if (!activeWorkspace || !isAdmin || !memberEmail.trim() || !memberTeamId) return
    setOrgMsg(null)
    try {
      const added = await assignOrgMember(activeWorkspace.organization_id, {
        email: memberEmail.trim(),
        role: memberRole,
        team_ids: [memberTeamId],
      })
      setMembers((prev) => [...prev, added].sort((a, b) => a.email.localeCompare(b.email)))
      setMemberEmail('')
      setOrgMsg({
        tone: 'green',
        text: `Added ${added.email} as ${added.role}. Ask them to refresh membership if already signed in.`,
      })
    } catch (err) {
      setOrgMsg({
        tone: 'red',
        text: err instanceof Error ? err.message : 'Unable to add member.',
      })
    }
  }

  async function handleToggleMemberRole(member: MemberResponse) {
    if (!activeWorkspace || !isAdmin || member.role === 'admin') return
    setOrgMsg(null)
    const nextRole: AssignableRole = member.role === 'member' ? 'manager' : 'member'
    try {
      const updated = await updateOrgMember(activeWorkspace.organization_id, member.user_id, {
        role: nextRole,
      })
      setMembers((prev) => prev.map((m) => (m.user_id === updated.user_id ? updated : m)))
      setOrgMsg({
        tone: 'green',
        text: `Updated ${updated.email} to ${updated.role}. Changes take effect immediately.`,
      })
    } catch (err) {
      setOrgMsg({
        tone: 'red',
        text: err instanceof Error ? err.message : 'Unable to update member role.',
      })
    }
  }

  async function handleToggleMemberTeam(member: MemberResponse, teamId: string) {
    if (!activeWorkspace || !isAdmin || member.role === 'admin') return
    setOrgMsg(null)
    const hasTeam = member.team_ids.includes(teamId)
    const nextTeamIds = hasTeam
      ? member.team_ids.filter((id) => id !== teamId)
      : [...member.team_ids, teamId]
    if (nextTeamIds.length === 0) {
      setOrgMsg({ tone: 'red', text: 'A member or manager must belong to at least one team.' })
      return
    }
    try {
      const updated = await updateOrgMember(activeWorkspace.organization_id, member.user_id, {
        team_ids: nextTeamIds,
      })
      setMembers((prev) => prev.map((m) => (m.user_id === updated.user_id ? updated : m)))
      setOrgMsg({ tone: 'green', text: `Updated team assignments for ${updated.email}.` })
    } catch (err) {
      setOrgMsg({
        tone: 'red',
        text: err instanceof Error ? err.message : 'Unable to update team assignments.',
      })
    }
  }

  async function handleGenerateCode(e: FormEvent) {
    e.preventDefault()
    if (!activeWorkspace || !isAdmin || !codeTeamId) return
    setCodeMsg(null)
    setNewlyCreatedCode(null)
    setCopiedCode(false)
    try {
      const hours = Number.parseInt(codeExpiryHours, 10)
      const maxUses = Number.parseInt(codeMaxUses, 10)
      const created = await createOrgJoinCode(activeWorkspace.organization_id, {
        team_id: codeTeamId,
        expires_in_hours: Number.isNaN(hours) ? 168 : hours,
        max_redemptions: Number.isNaN(maxUses) ? 20 : maxUses,
      })
      setNewlyCreatedCode(created)
      const { code: _omit, ...meta } = created
      setJoinCodes((prev) => [meta, ...prev])
      setCodeMsg({
        tone: 'green',
        text: `Generated Member join code for ${created.team_name}. Share it manually — it will not be shown again.`,
      })
    } catch (err) {
      setCodeMsg({
        tone: 'red',
        text: err instanceof Error ? err.message : 'Unable to generate join code.',
      })
    }
  }

  async function handleCopyGeneratedCode() {
    if (!newlyCreatedCode) return
    try {
      await navigator.clipboard.writeText(newlyCreatedCode.code)
      setCopiedCode(true)
      window.setTimeout(() => setCopiedCode(false), 2000)
    } catch {
      // Clipboard API may be unavailable
    }
  }

  async function executeConfirmedAction() {
    if (!activeWorkspace || !confirmAction) return
    const action = confirmAction
    setConfirmAction(null)
    try {
      if (action.kind === 'remove_member') {
        setOrgMsg(null)
        await removeOrgMember(activeWorkspace.organization_id, action.member.user_id)
        setMembers((prev) => prev.filter((m) => m.user_id !== action.member.user_id))
        setOrgMsg({
          tone: 'green',
          text: `Removed ${action.member.email} from ${activeWorkspace.organization_name}.`,
        })
      } else if (action.kind === 'revoke_code') {
        setCodeMsg(null)
        const updated = await revokeOrgJoinCode(activeWorkspace.organization_id, action.code.id)
        setJoinCodes((prev) => prev.map((jc) => (jc.id === updated.id ? updated : jc)))
        if (newlyCreatedCode?.id === updated.id) setNewlyCreatedCode(null)
        setCodeMsg({ tone: 'green', text: 'Join code revoked.' })
      } else if (action.kind === 'replace_code') {
        setCodeMsg(null)
        setCopiedCode(false)
        const created = await replaceOrgJoinCode(activeWorkspace.organization_id, action.code.id)
        setNewlyCreatedCode(created)
        await loadAdminData()
        setCodeMsg({
          tone: 'green',
          text: `Previous code revoked and replaced for ${created.team_name}. Copy the new code now.`,
        })
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Operation failed.'
      if (action.kind === 'remove_member') setOrgMsg({ tone: 'red', text: msg })
      else setCodeMsg({ tone: 'red', text: msg })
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
        <>
          <section className="rounded-xl border border-slate-200 bg-white p-6">
            <div className="flex items-center gap-2.5">
              <Users className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-slate-900">Teams & member access</h2>
            </div>

            {orgMsg && (
              <div
                role={orgMsg.tone === 'red' ? 'alert' : 'status'}
                className={`mt-3 flex items-center gap-2 rounded-lg border px-3 py-2 text-xs ${
                  orgMsg.tone === 'green'
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : 'border-red-200 bg-red-50 text-red-800'
                }`}
              >
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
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
                  Add registered user by email
                </h3>
                <p className="mt-1 text-[11px] text-slate-500">
                  The user must sign in to UPkeep once with Google first, or join via a team code.
                </p>
                <form onSubmit={(e) => void handleAddMember(e)} className="mt-2 space-y-2">
                  <input
                    type="email"
                    required
                    value={memberEmail}
                    onChange={(e) => setMemberEmail(e.target.value)}
                    placeholder="teammate@example.com"
                    aria-label="Member email"
                    className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-blue-600 focus:outline-none"
                  />
                  <div className="flex flex-wrap gap-2">
                    <select
                      value={memberRole}
                      onChange={(e) => setMemberRole(e.target.value as AssignableRole)}
                      aria-label="Member role"
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="member">Member (read-only)</option>
                      <option value="manager">Manager (register & scan)</option>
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
                      Add member
                    </button>
                  </div>
                </form>
              </div>
            </div>

            <div className="mt-6 overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">Member</th>
                    <th className="px-3 py-2.5">Role</th>
                    <th className="px-3 py-2.5">Assigned teams</th>
                    <th className="px-4 py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {members.map((m) => (
                    <tr key={m.user_id}>
                      <td className="px-4 py-2.5">
                        <div className="font-medium text-slate-900">{m.display_name}</div>
                        <div className="text-[11px] text-slate-500">{m.email}</div>
                      </td>
                      <td className="px-3 py-2.5">
                        <span className="inline-flex rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium uppercase text-slate-700">
                          {m.role}
                        </span>
                      </td>
                      <td className="px-3 py-2.5">
                        {m.role === 'admin' ? (
                          <span className="text-[11px] text-slate-500">All organization teams</span>
                        ) : (
                          <div className="flex flex-wrap gap-1.5">
                            {teams.map((t) => {
                              const assigned = m.team_ids.includes(t.id)
                              return (
                                <button
                                  key={t.id}
                                  type="button"
                                  onClick={() => void handleToggleMemberTeam(m, t.id)}
                                  className={`rounded-md border px-2 py-0.5 text-[11px] ${
                                    assigned
                                      ? 'border-blue-200 bg-blue-50 font-medium text-blue-700'
                                      : 'border-slate-200 bg-white text-slate-500 hover:bg-slate-50'
                                  }`}
                                >
                                  {teamNameById.get(t.id) ?? t.name}
                                </button>
                              )
                            })}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {m.role === 'admin' ? (
                          <span className="text-[11px] text-slate-400">Protected</span>
                        ) : (
                          <div className="inline-flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => void handleToggleMemberRole(m)}
                              className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                            >
                              {m.role === 'member' ? 'Promote to Manager' : 'Demote to Member'}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmAction({ kind: 'remove_member', member: m })}
                              aria-label={`Remove ${m.email}`}
                              className="inline-flex items-center gap-1 rounded-md border border-red-200 bg-white px-2 py-1 text-[11px] font-medium text-red-700 hover:bg-red-50"
                            >
                              <Trash2 className="h-3 w-3" aria-hidden="true" />
                              Remove
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-6">
            <div className="flex items-center gap-2.5">
              <KeyRound className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-slate-900">Team join codes</h2>
            </div>
            <p className="mt-1.5 text-xs text-slate-600">
              Generate a secure code for a specific team and share it manually (WhatsApp, Slack, or
              email). No email invitation is sent automatically. Join codes grant{' '}
              <strong>Member</strong> (read-only) access only.
            </p>

            {codeMsg && (
              <div
                role={codeMsg.tone === 'red' ? 'alert' : 'status'}
                className={`mt-3 flex items-center gap-2 rounded-lg border px-3 py-2 text-xs ${
                  codeMsg.tone === 'green'
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : 'border-red-200 bg-red-50 text-red-800'
                }`}
              >
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{codeMsg.text}</span>
              </div>
            )}

            {newlyCreatedCode && (
              <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 p-4">
                <p className="text-xs font-semibold text-amber-900">
                  Copy this join code now — it will never be shown again.
                </p>
                <p className="mt-0.5 text-[11px] text-amber-800">
                  Team: <strong>{newlyCreatedCode.team_name}</strong>. If lost, revoke and replace it.
                </p>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <code className="rounded-md border border-amber-200 bg-white px-3 py-1.5 font-mono text-xs font-semibold text-slate-900">
                    {newlyCreatedCode.code}
                  </code>
                  <button
                    type="button"
                    onClick={() => void handleCopyGeneratedCode()}
                    className="inline-flex items-center gap-1.5 rounded-md border border-amber-300 bg-white px-2.5 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-100"
                  >
                    {copiedCode ? (
                      <>
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                        Copy code
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}

            <form
              onSubmit={(e) => void handleGenerateCode(e)}
              className="mt-4 flex flex-wrap items-end gap-3"
            >
              <div>
                <label htmlFor="code-team" className="block text-xs font-medium text-slate-700">
                  Target team
                </label>
                <select
                  id="code-team"
                  value={codeTeamId}
                  onChange={(e) => setCodeTeamId(e.target.value)}
                  className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                >
                  {teams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="code-expiry" className="block text-xs font-medium text-slate-700">
                  Expires (hours)
                </label>
                <input
                  id="code-expiry"
                  type="number"
                  min={1}
                  max={720}
                  value={codeExpiryHours}
                  onChange={(e) => setCodeExpiryHours(e.target.value)}
                  className="mt-1 w-24 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                />
              </div>
              <div>
                <label htmlFor="code-max" className="block text-xs font-medium text-slate-700">
                  Max uses
                </label>
                <input
                  id="code-max"
                  type="number"
                  min={1}
                  max={1000}
                  value={codeMaxUses}
                  onChange={(e) => setCodeMaxUses(e.target.value)}
                  className="mt-1 w-24 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                />
              </div>
              <button
                type="submit"
                className="rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
              >
                Generate join code
              </button>
            </form>

            {joinCodes.length > 0 && (
              <div className="mt-4 overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-2">Team</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2">Uses</th>
                      <th className="px-3 py-2">Expires</th>
                      <th className="px-4 py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {joinCodes.map((jc) => (
                      <tr key={jc.id}>
                        <td className="px-4 py-2 font-medium text-slate-800">{jc.team_name}</td>
                        <td className="px-3 py-2">
                          <StatusBadge
                            label={jc.status}
                            tone={joinCodeBadgeTone(jc.status)}
                            icon={jc.status === 'active' ? 'check' : 'warn'}
                          />
                        </td>
                        <td className="px-3 py-2 font-mono text-[11px] text-slate-700">
                          {jc.redemption_count} / {jc.max_redemptions}
                        </td>
                        <td className="px-3 py-2 text-[11px] text-slate-600">
                          {formatDateTime(jc.expires_at)}
                        </td>
                        <td className="px-4 py-2 text-right">
                          {jc.status === 'active' && (
                            <div className="inline-flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => setConfirmAction({ kind: 'replace_code', code: jc })}
                                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                              >
                                <RefreshCw className="h-3 w-3" aria-hidden="true" />
                                Replace
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmAction({ kind: 'revoke_code', code: jc })}
                                className="rounded-md border border-red-200 bg-white px-2 py-1 text-[11px] font-medium text-red-700 hover:bg-red-50"
                              >
                                Revoke
                              </button>
                            </div>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {confirmAction && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-lg">
            <h3 className="text-sm font-semibold text-slate-900">
              {confirmAction.kind === 'remove_member'
                ? 'Remove organization member?'
                : confirmAction.kind === 'revoke_code'
                  ? 'Revoke join code?'
                  : 'Replace join code?'}
            </h3>
            <p className="mt-2 text-xs text-slate-600">
              {confirmAction.kind === 'remove_member'
                ? `Remove ${confirmAction.member.email} from ${activeWorkspace?.organization_name}? Their global UPkeep account, other organizations, dependencies, and scan history will be preserved.`
                : confirmAction.kind === 'revoke_code'
                  ? `Users will immediately be unable to redeem this join code for ${confirmAction.code.team_name}.`
                  : `This will revoke the existing code for ${confirmAction.code.team_name} and issue a new one.`}
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmAction(null)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void executeConfirmedAction()}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium text-white ${
                  confirmAction.kind === 'replace_code'
                    ? 'bg-blue-600 hover:bg-blue-700'
                    : 'bg-red-600 hover:bg-red-700'
                }`}
              >
                Confirm
              </button>
            </div>
          </div>
        </div>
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
          <li>Join codes are stored strictly as SHA-256 hashes, expire automatically, and grant Member access only.</li>
          <li>Secrets, database URLs, and optional GitHub tokens remain strictly backend-only.</li>
          <li>No reported vulnerabilities does not guarantee a package is free of security issues.</li>
        </ul>
      </section>
    </div>
  )
}
