import { AlertCircle, CheckCircle2, Loader2, Play, X } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { ApiError, registerDependency } from '../../services/api'
import type { Dependency } from '../../types/dependency'

interface RegisterDependencyModalProps {
  open: boolean
  onClose: () => void
  onRegistered: (dependency: Dependency) => void
  onScanNow: (dependency: Dependency) => void
}

const PACKAGE_NAME_RE = /^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$/

export function RegisterDependencyModal({
  open,
  onClose,
  onRegistered,
  onScanNow,
}: RegisterDependencyModalProps) {
  const [packageName, setPackageName] = useState('')
  const [installedVersion, setInstalledVersion] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [created, setCreated] = useState<Dependency | null>(null)

  if (!open) {
    return null
  }

  function resetAndClose() {
    setPackageName('')
    setInstalledVersion('')
    setError(null)
    setCreated(null)
    setSubmitting(false)
    onClose()
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (submitting) {
      return
    }

    const trimmedName = packageName.trim()
    const trimmedVersion = installedVersion.trim()

    if (!trimmedName || !PACKAGE_NAME_RE.test(trimmedName)) {
      setError(
        'Enter a valid PyPI package name (letters, digits, ".", "_", or "-", starting and ending with a letter or digit).',
      )
      return
    }
    if (!trimmedVersion) {
      setError('Enter the currently installed PEP 440 version (for example, 9.0.0).')
      return
    }

    setSubmitting(true)
    setError(null)
    try {
      const dep = await registerDependency({
        package_name: trimmedName,
        installed_version: trimmedVersion,
      })
      setCreated(dep)
      onRegistered(dep)
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 409) {
          setError(err.message || 'This dependency is already registered in the workspace.')
        } else if (err.status === 503) {
          setError(
            'Development workspace is not initialized. Run database/seed.sql against upkeep_dev first.',
          )
        } else {
          setError(err.message)
        }
      } else {
        setError('Unable to reach the backend API. Make sure FastAPI is running.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="register-dependency-title"
    >
      <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white shadow-lg">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <h2 id="register-dependency-title" className="text-base font-semibold text-slate-900">
            Register dependency
          </h2>
          <button
            type="button"
            onClick={resetAndClose}
            aria-label="Close modal"
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {created ? (
          <div className="space-y-4 p-5">
            <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" aria-hidden="true" />
              <div>
                <p className="font-medium">
                  Registered {created.package_name} ({created.installed_version})
                </p>
                <p className="mt-0.5 text-xs text-emerald-800">
                  Normalized identity: <code>{created.normalized_package_name}</code> @{' '}
                  <code>{created.canonical_version}</code>. Registration does not verify package
                  existence on PyPI yet — run a scan to fetch live metadata and advisories.
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={resetAndClose}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Done
              </button>
              <button
                type="button"
                onClick={() => {
                  const target = created
                  resetAndClose()
                  onScanNow(target)
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
              >
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                Scan now
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4 p-5" noValidate>
            <div>
              <label htmlFor="dep-ecosystem" className="block text-xs font-medium text-slate-700">
                Ecosystem
              </label>
              <input
                id="dep-ecosystem"
                type="text"
                value="PyPI"
                disabled
                className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600"
              />
            </div>

            <div>
              <label htmlFor="dep-name" className="block text-xs font-medium text-slate-700">
                Package name
              </label>
              <input
                id="dep-name"
                type="text"
                value={packageName}
                onChange={(e) => setPackageName(e.target.value)}
                placeholder="e.g. pillow"
                autoComplete="off"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div>
              <label htmlFor="dep-version" className="block text-xs font-medium text-slate-700">
                Installed version
              </label>
              <input
                id="dep-version"
                type="text"
                value={installedVersion}
                onChange={(e) => setInstalledVersion(e.target.value)}
                placeholder="e.g. 9.0.0"
                autoComplete="off"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
              <p className="mt-1 text-xs text-slate-500">
                Registration validates syntax only — PyPI existence is checked when you run a scan.
              </p>
            </div>

            {error && (
              <div
                className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800"
                role="alert"
              >
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-600" aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={resetAndClose}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
                Register dependency
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
