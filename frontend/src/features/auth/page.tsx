/**
 * /login and /signup — full-bleed 50/50 split OpenDue-inspired auth experience
 * in F&L Lime Voltage palette. Preserves Supabase email auth, password strength
 * meter, ToS consent, and error mapping.
 */

import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import type { Session } from '@supabase/supabase-js'
import { Link, useNavigate } from 'react-router-dom'
import emeraldMoonrise from '../../assets/emerald-moonrise.png'
import { Icon } from '../../components/icons'
import { ICONS } from '../../components/iconPaths'
import { Logo } from '../../components/Logo'
import { type Notice, NoticeBanner } from '../../components/ui'
import { supabase } from '../../services/supabase'

const PANEL_BULLETS = [
  'US ACH, Fedwire & Named EUR SEPA IBAN',
  'Due MPC Vault or self-custody 0x / Starknet',
  'Transparent FX quotes · 0% F&L markup',
] as const

const PANEL_METRICS = [
  { value: '2 min', label: 'Setup' },
  { value: '<60s', label: 'KYC / KYB' },
  { value: '0%', label: 'FX markup' },
] as const

function clearPostSignupFlag(): void {
  try {
    sessionStorage.removeItem('fl-post-signup')
  } catch {
    // Ignore storage access restrictions
  }
}

export function AuthPage({
  mode,
  session,
}: {
  mode: 'signin' | 'signup' | 'forgot' | 'reset'
  session?: Session | null
}) {
  const isSignup = mode === 'signup'
  const isForgot = mode === 'forgot'
  const isReset = mode === 'reset'
  const isSignin = mode === 'signin'
  const navigate = useNavigate()

  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [agreed, setAgreed] = useState(false)
  const [resetDone, setResetDone] = useState(false)
  const [formLoading, setFormLoading] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)

  const pwScore =
    password.length === 0
      ? 0
      : password.length >= 12 && /[A-Z]/.test(password) && /[0-9]/.test(password)
        ? 3
        : password.length >= 8
          ? 2
          : 1

  async function submitEmail(e: FormEvent) {
    e.preventDefault()
    setNotice(null)

    if (isForgot) {
      if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
        setNotice({
          kind: 'error',
          message: 'That email doesn’t look right — check and try again.',
        })
        return
      }
      setFormLoading(true)
      try {
        const { error } = await supabase.auth.resetPasswordForEmail(email.trim(), {
          redirectTo: `${window.location.origin}/reset-password`,
        })
        if (error) {
          setNotice({ kind: 'error', message: mapAuthError(error.message) })
        } else {
          setNotice({
            kind: 'success',
            message: 'Reset link sent! Check your inbox and open the link to set a new password.',
          })
        }
      } catch (err) {
        setNotice({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Something went wrong. Please try again.',
        })
      } finally {
        setFormLoading(false)
      }
      return
    }

    if (isReset) {
      if (!session) {
        setNotice({
          kind: 'error',
          message:
            'Your reset link is invalid or has expired. Please request a new password reset link.',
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
        const { error } = await supabase.auth.updateUser({ password })
        if (error) {
          setNotice({ kind: 'error', message: mapAuthError(error.message) })
        } else {
          setResetDone(true)
          setNotice({
            kind: 'success',
            message: 'Password updated! Taking you to your dashboard…',
          })
          window.setTimeout(() => navigate('/app', { replace: true }), 1400)
        }
      } catch (err) {
        setNotice({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Something went wrong. Please try again.',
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
    if (!/^\S+@\S+\.\S+$/.test(email)) {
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
        const { data, error } = await supabase.auth.signUp({
          email,
          password,
          options: {
            data: {
              full_name: [firstName, lastName].filter(Boolean).join(' '),
            },
          },
        })
        if (error) {
          clearPostSignupFlag()
          const lower = error.message.toLowerCase()
          const msg =
            lower.includes('database error saving new user') ||
            lower.includes('already registered') ||
            lower.includes('duplicate')
              ? 'An account with this email already exists. Please sign in instead.'
              : error.message
          setNotice({ kind: 'error', message: msg })
        } else if (
          data.user &&
          Array.isArray(data.user.identities) &&
          data.user.identities.length === 0
        ) {
          clearPostSignupFlag()
          setNotice({
            kind: 'error',
            message: 'An account with this email already exists. Please sign in instead.',
          })
        } else if (data.session) {
          navigate('/kyc', { replace: true })
        } else {
          clearPostSignupFlag()
          setNotice({
            kind: 'success',
            message: 'Account created! Check your inbox for the confirmation email, then log in.',
          })
        }
      } else {
        const { error } = await supabase.auth.signInWithPassword({
          email,
          password,
        })
        if (error) setNotice({ kind: 'error', message: mapAuthError(error.message) })
      }
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Something went wrong. Please try again.',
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
    <main className="page-enter grid min-h-screen w-full grid-cols-1 bg-[#FDFDFC] text-[#163300] lg:grid-cols-2">
      {/* Left Full-Bleed Deep-Forest Brand Panel */}
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-[#12260A] p-12 text-[#F4FAEB] lg:flex xl:p-16">
        <img
          src={emeraldMoonrise}
          alt=""
          aria-hidden
          className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-25"
        />
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              'radial-gradient(75% 60% at 20% 0%, rgba(159,232,112,0.18) 0%, rgba(14,31,3,0) 70%), linear-gradient(180deg, rgba(14,31,3,0.72) 0%, rgba(18,38,10,0.94) 100%)',
          }}
        />

        <div className="relative flex items-center justify-between gap-4">
          <Link to="/" aria-label="F&L home">
            <Logo variant="light" />
          </Link>
          <span className="rounded-full border border-[#33461F] bg-[#1A2E0E] px-4 py-1.5 text-[11px] font-bold uppercase tracking-[0.14em] text-[#9FE870]">
            USD · EUR · BASE
          </span>
        </div>

        <div className="relative max-w-lg py-10">
          <h2 className="text-5xl font-black uppercase leading-[0.94] tracking-[-0.04em] text-[#F4FAEB] xl:text-6xl">
            {isSignup ? (
              <>
                ONE PLATFORM.
                <br />
                <span className="text-[#9FE870]">GLOBAL RAILS.</span>
              </>
            ) : isForgot || isReset ? (
              <>
                ACCOUNT RECOVERY.
                <br />
                <span className="text-[#9FE870]">SECURE ACCESS.</span>
              </>
            ) : (
              <>
                YOUR TREASURY.
                <br />
                <span className="text-[#9FE870]">ALWAYS LIVE.</span>
              </>
            )}
          </h2>

          <p className="mt-6 text-base leading-relaxed text-[#C9E3AE]">
            {isSignup
              ? 'Open named USD checking and European IBAN accounts built for global earners and freight teams.'
              : isForgot || isReset
                ? 'Recover your credentials securely and get back to managing your global USD, EUR, and Base accounts.'
                : 'Manage virtual accounts, live FX quotes, custodial vaults, and worldwide payouts from one ledger.'}
          </p>

          <ul className="mt-8 space-y-4 text-sm text-[#E9F5DF]">
            {PANEL_BULLETS.map((item) => (
              <li key={item} className="flex items-center gap-3">
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#9FE870] text-[10px] font-black text-[#163300]">
                  ✓
                </span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="relative grid max-w-lg grid-cols-3 gap-6 border-t border-[#33461F] pt-7">
          {PANEL_METRICS.map((m) => (
            <div key={m.label}>
              <p className="font-mono text-2xl font-extrabold tracking-tight text-[#9FE870] tabular-nums sm:text-3xl">
                {m.value}
              </p>
              <p className="mt-1 text-xs font-medium text-[#A9BCA0]">{m.label}</p>
            </div>
          ))}
        </div>
      </aside>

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
                !isSignup ? 'bg-[#9FE870] text-[#163300]' : 'text-[#E9F5DF] hover:text-[#9FE870]'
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

          {isReset && !session && !resetDone && (
            <div className="mt-5 rounded-2xl border border-[#E6EAE4] bg-[#F3F5F0] p-4 text-xs text-[#45553B]">
              <p className="font-semibold text-[#163300]">No active recovery session detected.</p>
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
                {(isSignup || isReset) && password.length > 0 && (
                  <div className="mt-2 flex items-center gap-2">
                    <div className="flex flex-1 gap-1.5">
                      {[1, 2, 3].map((lvl) => (
                        <span
                          key={lvl}
                          className={`h-1.5 flex-1 rounded-full transition-colors ${
                            pwScore >= lvl
                              ? pwScore === 1
                                ? 'bg-[#F5A623]'
                                : pwScore === 2
                                  ? 'bg-[#5B8A1E]'
                                  : 'bg-[#163300]'
                              : 'bg-[#E6EAE4]'
                          }`}
                        />
                      ))}
                    </div>
                    <span className="text-[11px] font-semibold text-[#45553B]">
                      {pwScore === 1 ? 'At least 8 chars' : pwScore === 2 ? 'Good' : 'Strong'}
                    </span>
                  </div>
                )}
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
              disabled={formLoading || (isReset && (resetDone || !session))}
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

function AuthInput({
  label,
  labelRight,
  placeholder,
  value,
  onChange,
  type = 'text',
  autoComplete,
  onToggleVisibility,
  reveal,
}: {
  label: string
  labelRight?: ReactNode
  placeholder: string
  value: string
  onChange: (v: string) => void
  type?: string
  autoComplete?: string
  onToggleVisibility?: () => void
  reveal?: boolean
}) {
  const isPassword = type === 'password'
  const shown = isPassword && reveal ? 'text' : type
  return (
    <label className="block">
      <span className="mb-1.5 flex items-center justify-between gap-2">
        <span className="text-xs font-bold text-[#163300]">{label}</span>
        {labelRight}
      </span>
      <span className="relative block">
        <input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          type={shown}
          placeholder={placeholder}
          autoComplete={autoComplete}
          className="h-12 w-full rounded-2xl border border-[#E6EAE4] bg-[#F3F5F0]/75 px-4 text-[15px] text-[#163300] placeholder:text-[#45553B]/55 outline-none transition-all duration-150 focus:border-[#5B8A1E] focus:bg-[#FDFDFC] focus:ring-4 focus:ring-[#9FE870]/30"
        />
        {isPassword && onToggleVisibility && (
          <button
            type="button"
            onClick={onToggleVisibility}
            className="absolute right-3.5 top-1/2 -translate-y-1/2 text-[#45553B] transition-colors hover:text-[#163300]"
            aria-label={reveal ? 'Hide password' : 'Show password'}
          >
            {reveal ? <EyeOffIcon /> : <EyeIcon />}
          </button>
        )}
      </span>
    </label>
  )
}

function EyeIcon() {
  return (
    <svg
      width="19"
      height="19"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  )
}

function EyeOffIcon() {
  return (
    <svg
      width="19"
      height="19"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d="M10.6 5.1A9.8 9.8 0 0 1 12 5c6.5 0 10 7 10 7a17.4 17.4 0 0 1-2.3 3.2M6.1 6.1A17 17 0 0 0 2 12s3.5 7 10 7a9.9 9.9 0 0 0 5.9-1.9" />
      <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
      <path d="m3 3 18 18" />
    </svg>
  )
}

function mapAuthError(msg: string): string {
  if (/invalid login credentials/i.test(msg))
    return 'Email or password is incorrect. Try again or reset your password.'
  if (/email not confirmed/i.test(msg))
    return 'Confirm your email first — check your inbox for the F&L confirmation link.'
  if (/rate limit/i.test(msg)) return 'Too many attempts. Wait a minute and try again.'
  return msg
}
