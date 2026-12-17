import { Icon, ICONS } from '../../../components/icons'
import { USE_CASE_CARDS } from '../../../constants/site'

export function UseCasesSection({ onSignup }: { onSignup: () => void }) {
  return (
    <section id="use-cases" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 sm:py-24">
      <div className="relative py-10 text-center lg:py-20">
        {/* Desktop decorative Lime-Voltage corner badges matching OpenDue's floating builder cloud */}
        <div
          aria-hidden
          className="pointer-events-none absolute left-4 top-0 hidden h-24 w-24 flex-col items-center justify-center gap-1.5 rounded-3xl bg-[#12260A] text-xs font-bold text-[#9FE870] shadow-md lg:flex"
        >
          <Icon d={ICONS.bank} className="h-5 w-5" />
          <span>SEPA · ACH</span>
        </div>
        <div
          aria-hidden
          className="pointer-events-none absolute right-6 top-2 hidden h-24 w-24 flex-col items-center justify-center gap-1.5 rounded-3xl bg-[#F3F5F0] text-xs font-extrabold text-[#163300] lg:flex"
        >
          <Icon d={ICONS.wallet} className="h-5 w-5 text-[#5B8A1E]" />
          <span>Base 0x</span>
        </div>
        <div
          aria-hidden
          className="pointer-events-none absolute bottom-2 left-10 hidden h-24 w-24 flex-col items-center justify-center gap-1.5 rounded-3xl bg-[#E9F5DF] text-xs font-bold text-[#163300] lg:flex"
        >
          <Icon d={ICONS.inArrow} className="h-5 w-5 text-[#5B8A1E]" />
          <span>Collect</span>
        </div>
        <div
          aria-hidden
          className="pointer-events-none absolute bottom-0 right-10 hidden h-24 w-24 flex-col items-center justify-center gap-1.5 rounded-3xl bg-[#9FE870] text-xs font-extrabold text-[#163300] lg:flex"
        >
          <Icon d={ICONS.swapHorizontal} className="h-5 w-5" />
          <span>Convert</span>
        </div>

        <h2 className="mx-auto max-w-xl text-3xl font-bold tracking-tight text-[#163300] sm:text-5xl">
          Built for global earners and freight treasuries
        </h2>
        <p className="mx-auto mt-4 max-w-md text-sm leading-relaxed text-[#45553B] sm:text-base">
          Logistics teams, remote contractors, suppliers, and cross-border companies run their money
          movement on F&amp;L.
        </p>
      </div>

      <div className="mt-12 grid grid-cols-1 border-l border-t border-[#E6EAE4] sm:grid-cols-2 lg:grid-cols-3">
        {USE_CASE_CARDS.map((card) => (
          <button
            key={card.title}
            type="button"
            onClick={onSignup}
            className="group flex flex-col justify-between border-b border-r border-[#E6EAE4] bg-[#FDFDFC] p-5 text-left transition-colors hover:bg-[#F3F5F0]/70 sm:p-7"
          >
            <div>
              <div className="mb-4 flex items-center justify-between">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#E9F5DF] text-[#163300]">
                  <Icon d={ICONS[card.icon]} className="h-4 w-4" />
                </span>
                <Icon
                  d={ICONS.arrowRight}
                  className="h-4 w-4 text-[#163300] transition-transform group-hover:translate-x-1"
                />
              </div>
              <h3 className="text-lg font-bold tracking-tight text-[#163300]">{card.title}</h3>
              <p className="mt-2.5 text-sm leading-relaxed text-[#45553B]">{card.body}</p>
            </div>
            <p className="mt-6 text-xs font-semibold text-[#5B8A1E]">{card.tags}</p>
          </button>
        ))}
      </div>
    </section>
  )
}
