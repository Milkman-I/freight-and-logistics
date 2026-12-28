import emeraldMoonrise from '../../../assets/emerald-moonrise.png'
import { Icon, ICONS } from '../../../components/icons'

const SECURITY_BADGES = [
  { label: 'Sumsub KYC & KYB', icon: ICONS.userCheck },
  { label: 'Self-Custody Wallets · Account Isolation', icon: ICONS.lock },
  { label: 'Signed Webhook Audits', icon: ICONS.shieldCheck },
] as const

export function SecuritySection() {
  return (
    <section id="security" className="mx-auto max-w-6xl px-4 py-16 text-center sm:px-6 sm:py-24">
      <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E9F5DF] text-[#163300]">
        <Icon d={ICONS.lock} className="h-7 w-7" />
      </div>

      <h2 className="mx-auto mt-6 max-w-4xl text-[clamp(2.1rem,7.5vw,5.5rem)] font-black uppercase leading-[0.94] tracking-[-0.045em] text-[#163300]">
        SECURITY
        <br />
        IS EVERYTHING
      </h2>

      <p className="mx-auto mt-5 max-w-lg text-sm leading-relaxed text-[#45553B] sm:text-base">
        Security and compliance are built in from day one — automated KYC/KYB screening, strict
        per-account data isolation, self-custody wallet support, and signed authentication in one
        platform.
      </p>

      <div className="relative mx-auto mt-10 flex min-h-[20rem] flex-col justify-end overflow-hidden rounded-[28px] border border-[#33461F] bg-[#12260A] p-5 sm:mt-12 sm:h-80 sm:rounded-[36px] sm:p-6">
        <img
          src={emeraldMoonrise}
          alt="Secure custodial infrastructure"
          className="absolute inset-0 h-full w-full object-cover opacity-50"
        />
        <div
          aria-hidden
          className="absolute inset-0 bg-gradient-to-t from-[#0E1F03]/95 via-[#12260A]/55 to-transparent"
        />

        <div className="absolute right-5 top-5 z-10 flex h-11 w-11 items-center justify-center rounded-full border border-[#33461F] bg-[#163300] text-[#9FE870] sm:right-6 sm:top-6 sm:h-12 sm:w-12">
          <Icon d={ICONS.shieldCheck} className="h-5 w-5 sm:h-6 sm:w-6" />
        </div>

        <div className="relative z-10 mt-auto flex flex-wrap justify-center gap-2.5 pt-20 sm:gap-3">
          {SECURITY_BADGES.map((badge) => (
            <span
              key={badge.label}
              className="inline-flex items-center gap-2 rounded-full border border-[#33461F] bg-[#163300]/90 px-3.5 py-2 text-xs font-bold text-[#E9F5DF] sm:px-4"
            >
              <Icon d={badge.icon} className="h-3.5 w-3.5 text-[#9FE870]" />
              <span>{badge.label}</span>
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}
