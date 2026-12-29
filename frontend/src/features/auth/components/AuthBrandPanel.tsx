import { Link } from 'react-router-dom'
import emeraldMoonrise from '../../../assets/emerald-moonrise.png'
import { Logo } from '../../../components/Logo'
import type { AuthMode } from '../authErrors'

const PANEL_BULLETS = [
  'US ACH, Fedwire & Named EUR SEPA IBAN',
  'Self-custody 0x / Starknet settlement wallets',
  'Transparent upfront FX quotes before you confirm',
] as const

const PANEL_METRICS = [
  { value: '2 min', label: 'Setup' },
  { value: '<60s', label: 'KYC / KYB' },
  { value: '24/7', label: 'Settlement' },
] as const

export function AuthBrandPanel({ mode }: { mode: AuthMode }) {
  const isSignup = mode === 'signup'
  const isRecovery = mode === 'forgot' || mode === 'reset'

  return (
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
          USD · EUR · GLOBAL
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
          ) : isRecovery ? (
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
            : isRecovery
              ? 'Recover your credentials securely and get back to managing your global USD and EUR accounts.'
              : 'Manage virtual accounts, live FX quotes, external wallets, and worldwide payouts from one ledger.'}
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
  )
}
