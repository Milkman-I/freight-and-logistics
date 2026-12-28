/**
 * /login, /signup, /forgot-password, /reset-password — full-bleed 50/50 split
 * auth experience wired to FastAPI JWT authentication, password reset tokens,
 * forced password reset handling (403 password_reset_required), and strength meter.
 */

import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Icon, ICONS } from '../../components/icons'
import { Logo } from '../../components/Logo'
import { type Notice, NoticeBanner } from '../../components/ui'
import { ApiError, forgotPassword, login, resetPassword, signup } from '../../services/api'
import { setAuthSession } from '../../services/auth'
import { type AuthMode, isValidEmail, mapAuthError, mapSignupError } from './authErrors'
import { AuthBrandPanel } from './components/AuthBrandPanel'
import { AuthInput } from './components/AuthInput'
import { PasswordStrengthMeter } from './components/PasswordStrengthMeter'

function clearPostSignupFlag(): void {
  try {
    sessionStorage.removeItem('fl-post-signup')
  } catch {
    // Ignore storage access restrictions
  }
}

export function AuthPage({ mode }: { mode: AuthMode }) {
  const isSignup = mode === 'signup'
  const isForgot = mode === 'forgot'
  const isReset = mode === 'reset'
  const isSignin = mode === 'signin'
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const resetToken = searchParams.get('token')?.trim() ?? ''

  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [agreed, setAgreed] = useState(false)
  const [resetDone, setResetDone] = useState(false)
  const [resetRequiredEmail, setResetRequiredEmail] = useState<string | null>(null)
  const [formLoading, setFormLoading] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)
  const resetTimerRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (resetTimerRef.current !== null) {
        window.clearTimeout(resetTimerRef.current)
      }
    }
  }, [])

  async function submitEmail(e: FormEvent) {
    e.preventDefault()
    setNotice(null)
    const trimmedEmail = email.trim()

    if (isForgot) {
      if (!isValidEmail(trimmedEmail)) {
        setNotice({
          kind: 'error',
          message: 'That email doesn’t look right — check and try again.',
        })
        return
      }
      setFormLoading(true)
      try {
        const res = await forgotPassword(trimmedEmail)
        setNotice({
          kind: 'success',
          message:
            res.message ||
            'If an account exists for that email, a password reset link has been sent.',
        })
      } catch (err) {
        const msg = err instanceof ApiError ? mapAuthError(err.message) : 'Something went wrong.'
        setNotice({ kind: 'error', message: msg })
      } finally {
        setFormLoading(false)
      }
      return
    }

    if (isReset) {
      if (!resetToken) {
        setNotice({
          kind: 'error',
          message:
            'Your reset link is missing or invalid. Please request a new password reset link.',
        })
        return
      }
      if (password.length < 8) {
        setNotice({ kind: 'error', message: 'Password must be at least 8 characters.' })
        return
      }
      if (password !== confirmPassword) {
        setNotice({ kind: 'error', message: 'Passwords do not match — check and try again.' })
        return
      }
      setFormLoading(true)
      try {
        await resetPassword(resetToken, password)
        setResetDone(true)
        setNotice({
          kind: 'success',
          message: 'Password updated! Taking you to sign in…',
        })
        if (resetTimerRef.current !== null) {
          window.clearTimeout(resetTimerRef.current)
        }
        resetTimerRef.current = window.setTimeout(() => navigate('/login', { replace: true }), 1400)
      } catch (err) {
        setNotice({
          kind: 'error',
          message:
            err instanceof Error
              ? mapAuthError(err.message)
              : 'Something went wrong. Please try again.',
        })
      } finally {
        setFormLoading(false)
      }
      return
    }

    if (isSignup) {
      if (!agreed) {
        setNotice({
          kind: 'error',
          message: 'Please agree to the Terms of Service & Privacy Policy to continue.',
        })
        return
      }
      if (password.length < 8) {
        setNotice({ kind: 'error', message: 'Password must be at least 8 characters.' })
        return
      }
    }
    if (!isValidEmail(trimmedEmail)) {
      setNotice({ kind: 'error', message: 'That email doesn’t look right — check and try again.' })
      return
    }

    setFormLoading(true)
    try {
      if (isSignup) {
        try {
          sessionStorage.setItem('fl-post-signup', '1')
        } catch {
          // Ignore storage access restrictions
        }
        const res = await signup({
          email: trimmedEmail,
          password,
          full_name: [firstName.trim(), lastName.trim()].filter(Boolean).join(' '),
        })
        setAuthSession({
          accessToken: res.access_token,
          refreshToken: res.refresh_token,
          user: res.user,
        })
        navigate('/kyc', { replace: true })
      } else {
        const res = await login({ email: trimmedEmail, password })
        setAuthSession({
          accessToken: res.access_token,
          refreshToken: res.refresh_token,
          user: res.user,
        })
      }
    } catch (err) {
      if (isSignup) clearPostSignupFlag()
      if (err instanceof ApiError && err.status === 403 && err.code === 'password_reset_required') {
        setResetRequiredEmail(trimmedEmail)
        setNotice({
          kind: 'error',
          message:
            err.message ||
            'For security, please reset your password before signing in to your account.',
        })
      } else if (err instanceof ApiError) {
        setNotice({
          kind: 'error',
          message: isSignup ? mapSignupError(err.message) : mapAuthError(err.message),
        })
      } else {
        setNotice({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Something went wrong. Please try again.',
        })
      }
    } finally {
      setFormLoading(false)
    }
  }

  async function handleSendRequiredReset() {
    if (!resetRequiredEmail) return
    setFormLoading(true)
    setNotice(null)
    try {
      const res = await forgotPassword(resetRequiredEmail)
      setResetRequiredEmail(null)
      setNotice({
        kind: 'success',
        message:
          res.message ||
          'Reset link sent! Check your inbox and open the link to set a new password.',
      })
    } catch (err) {
      setNotice({
        kind: 'error',
        message:
          err instanceof Error
            ? mapAuthError(err.message)
            : 'Could not send reset email. Please try again.',
      })
    } finally {
      setFormLoading(false)
    }
  }

  const ctaLabel = isSignup
    ? 'Create account'
    : isForgot
      ? 'Send reset link'
      : isReset
        ? 'Update password'
        : 'Sign in'

  return (
    <main className="grid min-h-screen w-full grid-cols-1 bg-[#FDFDFC] text-[#163300] lg:grid-cols-2">
      {/* Left Full-Bleed Deep-Forest Brand Panel */}
      <AuthBrandPanel mode={mode} />

      {/* Right Full-Height Crisp Form Workspace */}
      <section className="flex min-h-screen flex-col justify-between px-4 py-4 sm:px-10 sm:py-6 lg:px-14 xl:px-20">
        {/* Top Utility Bar */}
        <div className="flex items-center justify-between gap-2 sm:gap-3">
          <Link to="/" aria-label="F&L home" className="shrink-0 lg:hidden">
            <Logo variant="dark" />
          </Link>

          <div className="flex shrink-0 items-center rounded-full bg-[#163300] p-0.5 sm:p-1">
            <button
              type="button"
              onClick={() => navigate('/login')}
              className={`whitespace-nowrap rounded-full px-2.5 py-1.5 text-[9px] font-bold uppercase tracking-[0.04em] transition-colors sm:px-4 sm:py-1.5 sm:text-[11px] sm:tracking-[0.08em] ${
                isSignin ? 'bg-[#9FE870] text-[#163300]' : 'text-[#E9F5DF] hover:text-[#9FE870]'
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => navigate('/signup')}
              className={`whitespace-nowrap rounded-full px-2.5 py-1.5 text-[9px] font-bold uppercase tracking-[0.04em] transition-colors sm:px-4 sm:py-1.5 sm:text-[11px] sm:tracking-[0.08em] ${
                isSignup ? 'bg-[#9FE870] text-[#163300]' : 'text-[#E9F5DF] hover:text-[#9FE870]'
              }`}
            >
              Open account
            </button>
          </div>

          <button
            type="button"
            onClick={() => navigate('/')}
            aria-label="Back to website"
            className="ml-auto inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-[#E6EAE4] bg-[#F3F5F0] px-2.5 py-1.5 text-[10px] font-bold text-[#163300] transition-colors hover:bg-[#E9F5DF] sm:gap-2 sm:px-4 sm:py-2 sm:text-xs"
          >
            <Icon d={ICONS.arrowLeft} className="h-3 w-3 sm:h-3.5 sm:w-3.5" />
            <span className="sm:hidden">Back</span>
            <span className="hidden sm:inline">Back to website</span>
          </button>
        </div>

        {/* Centered Auth Form */}
        <div className="mx-auto w-full max-w-[440px] py-10">
          <span className="inline-flex rounded-full bg-[#E9F5DF] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.14em] text-[#5B8A1E]">
            {isSignup
              ? 'Individual KYC & Business KYB'
              : isForgot || isReset
                ? 'Account Recovery'
                : 'Member Access'}
          </span>

          <h1 className="mt-4 text-3xl font-black tracking-[-0.035em] text-[#163300] sm:text-4xl">
            {isSignup
              ? 'Open your F&L account'
              : isForgot
                ? 'Reset your password'
                : isReset
                  ? 'Set a new password'
                  : 'Welcome back'}
          </h1>
          <p className="mt-2 text-sm text-[#45553B]">
            {isSignup
              ? 'Set up credentials for individual verification or freight business treasury.'
              : isForgot
                ? 'Enter the email linked to your F&L account and we’ll send you a secure reset link.'
                : isReset
                  ? 'Choose a strong new password (at least 8 characters) to secure your account.'
                  : 'Sign in to manage virtual accounts, wallets, and global payouts.'}
          </p>

          <NoticeBanner notice={notice} onDismiss={() => setNotice(null)} className="mt-5" />

          {resetRequiredEmail && isSignin && (
            <div className="mt-4 rounded-2xl border border-[#C4CCB4] bg-[#F3F5F0] p-4 text-xs text-[#45553B]">
              <p className="font-semibold text-[#163300]">Password reset required</p>
              <p className="mt-1">
                We upgraded our authentication system. Send a secure reset link to{' '}
                <strong className="text-[#163300]">{resetRequiredEmail}</strong> to choose a new
                password.
              </p>
              <button
                type="button"
                disabled={formLoading}
                onClick={() => void handleSendRequiredReset()}
                className="mt-3 rounded-full bg-[#163300] px-4 py-2 text-[11px] font-bold uppercase tracking-[0.08em] text-[#9FE870] disabled:opacity-50"
              >
                {formLoading ? 'Sending…' : 'Send reset link'}
              </button>
            </div>
          )}

          {isReset && !resetToken && !resetDone && (
            <div className="mt-5 rounded-2xl border border-[#E6EAE4] bg-[#F3F5F0] p-4 text-xs text-[#45553B]">
              <p className="font-semibold text-[#163300]">No reset token detected.</p>
              <p className="mt-1">
                Open this page from the link in your reset email, or{' '}
                <Link
                  to="/forgot-password"
                  className="font-bold text-[#5B8A1E] underline underline-offset-2 hover:text-[#163300]"
                >
                  Request a new reset link
                </Link>
                .
              </p>
            </div>
          )}

          <form onSubmit={submitEmail} className="mt-7 space-y-4" noValidate>
            {isSignup && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <AuthInput
                  label="First name"
                  placeholder="Jane"
                  value={firstName}
                  onChange={setFirstName}
                  autoComplete="given-name"
                />
                <AuthInput
                  label="Last name"
                  placeholder="Doe"
                  value={lastName}
                  onChange={setLastName}
                  autoComplete="family-name"
                />
              </div>
            )}

            {!isReset && (
              <AuthInput
                label="Work or personal email"
                placeholder="you@company.com"
                type="email"
                value={email}
                onChange={setEmail}
                autoComplete="email"
              />
            )}

            {!isForgot && (
              <div>
                <AuthInput
                  label={isReset ? 'New password' : isSignup ? 'Create password' : 'Password'}
                  labelRight={
                    isSignin ? (
                      <Link
                        to="/forgot-password"
                        className="text-xs font-bold text-[#5B8A1E] underline-offset-4 hover:text-[#163300] hover:underline"
                      >
                        Forgot password?
                      </Link>
                    ) : undefined
                  }
                  placeholder={isSignup || isReset ? '8+ characters' : 'Your password'}
                  type="password"
                  value={password}
                  onChange={setPassword}
                  autoComplete={isSignup || isReset ? 'new-password' : 'current-password'}
                  onToggleVisibility={() => setShowPassword((s) => !s)}
                  reveal={showPassword}
                />
                {(isSignup || isReset) && <PasswordStrengthMeter password={password} />}
              </div>
            )}

            {isReset && (
              <AuthInput
                label="Confirm new password"
                placeholder="Re-enter your new password"
                type="password"
                value={confirmPassword}
                onChange={setConfirmPassword}
                autoComplete="new-password"
                onToggleVisibility={() => setShowConfirmPassword((s) => !s)}
                reveal={showConfirmPassword}
              />
            )}

            {isSignup && (
              <label className="flex cursor-pointer items-start gap-2.5 pt-1 text-[13px] text-[#45553B]">
                <input
                  type="checkbox"
                  checked={agreed}
                  onChange={(e) => setAgreed(e.target.checked)}
                  className="peer sr-only"
                />
                <span
                  aria-hidden
                  className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-md border-2 transition-colors peer-focus-visible:ring-4 peer-focus-visible:ring-[#9FE870]/40 ${
                    agreed
                      ? 'border-[#163300] bg-[#9FE870] text-[#163300]'
                      : 'border-[#C4CCB4] bg-[#FDFDFC]'
                  }`}
                >
                  {agreed && (
                    <svg width="11" height="11" viewBox="0 0 12 12" fill="none">
                      <path
                        d="M2 6.2 4.6 9 10 3.4"
                        stroke="#163300"
                        strokeWidth="2.2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  )}
                </span>
                <span>
                  I agree to the{' '}
                  <Link
                    to="/terms"
                    className="font-bold text-[#163300] underline underline-offset-2 hover:text-[#5B8A1E]"
                  >
                    Terms of Service
                  </Link>{' '}
                  and{' '}
                  <Link
                    to="/privacy"
                    className="font-bold text-[#163300] underline underline-offset-2 hover:text-[#5B8A1E]"
                  >
                    Privacy Policy
                  </Link>
                </span>
              </label>
            )}

            <button
              type="submit"
              disabled={formLoading || (isReset && (resetDone || !resetToken))}
              className="!mt-6 h-12 w-full rounded-full bg-[#163300] text-xs font-bold uppercase tracking-[0.12em] text-[#9FE870] transition-transform hover:-translate-y-0.5 disabled:opacity-50"
            >
              {formLoading ? 'Working…' : ctaLabel}
            </button>
          </form>

          <div className="mt-6 flex items-center justify-between text-xs text-[#45553B]">
            <span>
              {isForgot || isReset
                ? 'Remembered your password?'
                : isSignup
                  ? 'Already have an account?'
                  : 'New to Freight & Logistics?'}
            </span>
            <Link
              to={isForgot || isReset ? '/login' : isSignup ? '/login' : '/signup'}
              className="font-bold text-[#163300] underline underline-offset-4 hover:text-[#5B8A1E]"
            >
              {isForgot || isReset ? 'Back to sign in' : isSignup ? 'Sign in' : 'Open an account'}
            </Link>
          </div>

          <p className="mt-4 text-xs leading-relaxed text-[#45553B]">
            Identity or business verification is required after sign-up before wallets and bank
            rails unlock.
          </p>
        </div>

        {/* Bottom Micro Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E6EAE4] pt-4 text-xs text-[#45553B]">
          <span>© 2026 Freight And Logistics LLC</span>
          <div className="flex items-center gap-4">
            <Link to="/terms" className="transition-colors hover:text-[#163300]">
              Terms
            </Link>
            <Link to="/privacy" className="transition-colors hover:text-[#163300]">
              Privacy
            </Link>
          </div>
        </div>
      </section>
    </main>
  )
}
