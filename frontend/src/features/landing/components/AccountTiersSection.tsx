import { Icon, ICONS } from '../../../components/icons'
import { ACCOUNT_TIERS } from '../../../constants/site'

export function AccountTiersSection({ onSignup }: { onSignup: () => void }) {
  return (
    <section className="mx-auto max-w-6xl px-4 pb-16 sm:px-6 sm:pb-20">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="flex items-center gap-3 text-3xl font-bold tracking-tight text-[#163300] sm:text-4xl">
            <span className="h-3 w-3 shrink-0 rounded-full bg-[#163300]" aria-hidden />
            <span>One platform for personal and treasury flows</span>
          </h2>
          <p className="mt-2 text-sm text-[#45553B] sm:text-base">
            Pick the verification track that matches how you collect and disburse.
          </p>
        </div>
      </div>

      <div className="mt-10 grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Personal dark card */}
        <div className="flex flex-col justify-between rounded-[28px] bg-[#163300] p-6 text-[#F4FAEB] sm:rounded-[36px] sm:p-10">
          <div>
            <p className="inline-flex items-center gap-2 text-2xl font-black uppercase tracking-tight text-[#9FE870]">
              <Icon d={ICONS.user} className="h-5 w-5" />
              <span>{ACCOUNT_TIERS.individual.wordmark}</span>
            </p>
            <h3 className="mt-6 text-2xl font-bold tracking-tight text-[#F4FAEB]">
              {ACCOUNT_TIERS.individual.title}
            </h3>
            <p className="mt-2 text-sm text-[#C9E3AE]">{ACCOUNT_TIERS.individual.subtitle}</p>
            <ul className="mt-6 space-y-2.5 text-sm text-[#E9F5DF]">
              {ACCOUNT_TIERS.individual.bullets.map((bullet) => (
                <li key={bullet} className="flex items-start gap-2.5">
                  <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#9FE870] text-[#163300]">
                    <Icon d={ICONS.check} className="h-2.5 w-2.5" />
                  </span>
                  <span>{bullet}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-8 flex items-center justify-between border-t border-[#33461F] pt-6">
            <div>
              <p className="text-xs font-bold text-[#F4FAEB]">{ACCOUNT_TIERS.individual.badge}</p>
              <p className="text-xs text-[#A9BCA0]">{ACCOUNT_TIERS.individual.cta}</p>
            </div>
            <button
              type="button"
              onClick={onSignup}
              aria-label={ACCOUNT_TIERS.individual.cta}
              className="flex h-11 w-11 items-center justify-center rounded-full bg-[#9FE870] text-[#163300] transition-transform hover:translate-x-0.5"
            >
              <Icon d={ICONS.arrowRight} className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Business spring card */}
        <div className="flex flex-col justify-between rounded-[28px] border border-[#E6EAE4] bg-[#E9F5DF] p-6 text-[#163300] sm:rounded-[36px] sm:p-10">
          <div>
            <p className="inline-flex items-center gap-2 text-2xl font-black uppercase tracking-tight text-[#5B8A1E]">
              <Icon d={ICONS.building} className="h-5 w-5" />
              <span>{ACCOUNT_TIERS.business.wordmark}</span>
            </p>
            <h3 className="mt-6 text-2xl font-bold tracking-tight text-[#163300]">
              {ACCOUNT_TIERS.business.title}
            </h3>
            <p className="mt-2 text-sm text-[#45553B]">{ACCOUNT_TIERS.business.subtitle}</p>
            <ul className="mt-6 space-y-2.5 text-sm text-[#163300]">
              {ACCOUNT_TIERS.business.bullets.map((bullet) => (
                <li key={bullet} className="flex items-start gap-2.5">
                  <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#163300] text-[#9FE870]">
                    <Icon d={ICONS.check} className="h-2.5 w-2.5" />
                  </span>
                  <span>{bullet}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-8 flex items-center justify-between border-t border-[#C4CCB4] pt-6">
            <div>
              <p className="text-xs font-bold text-[#163300]">{ACCOUNT_TIERS.business.badge}</p>
              <p className="text-xs text-[#45553B]">{ACCOUNT_TIERS.business.cta}</p>
            </div>
            <button
              type="button"
              onClick={onSignup}
              aria-label={ACCOUNT_TIERS.business.cta}
              className="flex h-11 w-11 items-center justify-center rounded-full bg-[#163300] text-[#9FE870] transition-transform hover:translate-x-0.5"
            >
              <Icon d={ICONS.arrowRight} className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </section>
  )
}
