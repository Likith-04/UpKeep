import { AlertCircle, Lock, ShieldCheck } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { getGoogleLoginUrl } from '../services/api'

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
  const [searchParams] = useSearchParams()
  const errorKey = searchParams.get('error')
  const errorMessage = (errorKey && OAUTH_ERRORS[errorKey]) || sessionMessage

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

        {errorMessage && (
          <div
            role="alert"
            className="mt-5 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{errorMessage}</span>
          </div>
        )}

        <a
          href={getGoogleLoginUrl('/')}
          className="mt-6 flex w-full items-center justify-center gap-2.5 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 shadow-xs transition-colors hover:bg-slate-50"
        >
          <Lock className="h-4 w-4 text-slate-500" aria-hidden="true" />
          Continue with Google
        </a>

        <p className="mt-5 text-center text-[11px] leading-relaxed text-slate-400">
          UPkeep uses Google OpenID Connect with minimal scopes (<code>openid</code>,{' '}
          <code>email</code>, <code>profile</code>) and opaque HttpOnly server-side sessions.
        </p>
      </div>
    </div>
  )
}
