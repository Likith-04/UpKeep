import { AlertCircle, Eye, EyeOff, Loader2, Lock, ShieldCheck } from 'lucide-react'
import { type FormEvent, useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { ApiError, fetchAuthConfig, getGoogleLoginUrl } from '../services/api'

const OAUTH_ERRORS: Record<string, string> = {
  access_denied: 'Google sign-in was cancelled or denied.',
  invalid_state: 'Your sign-in session expired or failed CSRF validation. Please try again.',
  missing_code: 'Google did not return an authorization code. Please try again.',
  oauth_not_configured: 'Google OAuth credentials are not configured on this server.',
  verification_failed: 'Unable to verify your Google identity token. Ensure your email is verified.',
}

interface LoginPageProps {
  sessionMessage?: string | null
}

export function LoginPage({ sessionMessage }: LoginPageProps) {
  const { loginWithDemo } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const errorKey = searchParams.get('error')
  const oauthErrorMessage = (errorKey && OAUTH_ERRORS[errorKey]) || sessionMessage

  const [demoEnabled, setDemoEnabled] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [demoError, setDemoError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void fetchAuthConfig(controller.signal)
      .then((cfg) => setDemoEnabled(Boolean(cfg.demo_login_enabled)))
      .catch(() => setDemoEnabled(false))
    return () => controller.abort()
  }, [])

  async function handleDemoSubmit(e: FormEvent) {
    e.preventDefault()
    if (submitting || !email.trim() || !password) return
    setSubmitting(true)
    setDemoError(null)
    try {
      await loginWithDemo(email.trim(), password)
      setPassword('')
      navigate('/')
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        setDemoError(err.message)
      } else {
        setDemoError(err instanceof Error ? err.message : 'Invalid email or password.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-slate-900">UPkeep</h1>
            <p className="text-xs text-slate-500">Team Open-Source Dependency & Security Hub</p>
          </div>
        </div>

        <p className="mt-6 text-sm text-slate-600">
          Monitor PyPI package health, OSV security advisories, and upstream GitHub maintenance
          across your organization’s engineering teams.
        </p>

        {oauthErrorMessage && (
          <div
            role="alert"
            className="mt-5 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{oauthErrorMessage}</span>
          </div>
        )}

        <a
          href={getGoogleLoginUrl('/')}
          className="mt-6 flex w-full items-center justify-center gap-2.5 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 shadow-xs transition-colors hover:bg-slate-50"
        >
          <Lock className="h-4 w-4 text-slate-500" aria-hidden="true" />
          Continue with Google
        </a>

        {demoEnabled && (
          <div className="mt-6">
            <div className="relative flex items-center py-2">
              <div className="flex-grow border-t border-slate-200" />
              <span className="mx-3 shrink-0 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                OR
              </span>
              <div className="flex-grow border-t border-slate-200" />
            </div>

            <div className="mt-2">
              <h2 className="text-sm font-semibold text-slate-900">Demo Access</h2>
              <p className="mt-1 text-xs text-slate-500">
                Demo accounts are provided for evaluation and testing.
              </p>

              {demoError && (
                <div
                  role="alert"
                  className="mt-3 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-800"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{demoError}</span>
                </div>
              )}

              <form onSubmit={(e) => void handleDemoSubmit(e)} className="mt-3 space-y-3">
                <div>
                  <label htmlFor="demo-email" className="block text-xs font-medium text-slate-700">
                    Email
                  </label>
                  <input
                    id="demo-email"
                    type="email"
                    autoComplete="username"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="Enter demo email"
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                  />
                </div>
                <div>
                  <label htmlFor="demo-password" className="block text-xs font-medium text-slate-700">
                    Password
                  </label>
                  <div className="relative mt-1">
                    <input
                      id="demo-password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="current-password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter demo password"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 pr-10 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-600"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <Eye className="h-4 w-4" aria-hidden="true" />
                      )}
                    </button>
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                  Sign in
                </button>
              </form>
            </div>
          </div>
        )}

        <p className="mt-5 text-center text-[11px] leading-relaxed text-slate-500">
          UPkeep is an open-source dependency monitoring demo project by Likith Raj H (Progress
          Software AI Engineering Intern assignment). Demo Access accepts only issued sandbox
          credentials — never enter your personal Google password in this form.{' '}
          <a
            href="https://github.com/Likith-04/UpKeep"
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-blue-700 hover:underline"
          >
            View source on GitHub
          </a>
          .
        </p>
      </div>
    </div>
  )
}
