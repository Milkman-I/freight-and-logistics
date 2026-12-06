import { useState } from 'react'
import { Icon } from '../../../components/icons'
import { ICONS } from '../../../components/iconPaths'

const CORRIDORS = [
  {
    id: 'usd-eur',
    label: 'USD → EUR',
    from: 'USD',
    to: 'EUR',
    amount: '€9,214.00',
    rail: 'ACH / Wire → SEPA Instant',
  },
  {
    id: 'eur-usdc',
    label: 'EUR → USDC',
    from: 'EUR',
    to: 'USDC',
    amount: '$10,852.00',
    rail: 'Named EUR IBAN → Base',
  },
  {
    id: 'usd-base',
    label: 'USD → Base',
    from: 'USD',
    to: 'Base',
    amount: '$25,000.00',
    rail: 'US Checking → 0x MPC Vault',
  },
] as const

const DOT_ROWS = [4, 8, 10, 12, 14, 14, 14, 12, 10, 8, 4]

export function CorridorGlobe() {
  const [selected, setSelected] = useState(0)
  const corridor = CORRIDORS[selected]

  return (
    <section
      id="rails"
      className="relative overflow-hidden bg-[#163300] py-14 text-[#F4FAEB] sm:py-24"
    >
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(55% 65% at 50% 45%, rgba(159,232,112,0.16) 0%, rgba(22,51,0,0) 75%)',
        }}
      />

      <div className="relative mx-auto max-w-6xl px-4 sm:px-6">
        {/* Center corridor visualization matching OpenDue's dotted globe band */}
        <div className="relative grid grid-cols-1 items-center gap-8 py-4 md:grid-cols-[1fr_auto_1fr]">
          <div className="text-center md:text-left">
            <p className="inline-flex items-center gap-2.5 text-3xl font-extrabold tracking-tight text-[#F4FAEB] sm:text-5xl">
              <Icon d={ICONS.arrowRight} className="h-7 w-7 text-[#9FE870] sm:h-9 sm:w-9" />
              <span>{corridor.from}</span>
            </p>
          </div>

          <div className="relative flex items-center justify-center">
            <svg viewBox="0 0 280 280" className="h-60 w-60 sm:h-72 sm:w-72" aria-hidden>
              {DOT_ROWS.map((count, rIdx) => {
                const y = 30 + rIdx * 22
                const spacing = 17
                const startX = 140 - ((count - 1) * spacing) / 2
                return Array.from({ length: count }).map((_, cIdx) => {
                  const x = startX + cIdx * spacing
                  const highlight = (rIdx + cIdx) % 5 === 0
                  return (
                    <circle
                      key={`${rIdx}-${cIdx}`}
                      cx={x}
                      cy={y}
                      r={highlight ? 4.4 : 3.6}
                      fill={highlight ? '#9FE870' : '#E9F5DF'}
                      fillOpacity={highlight ? 0.55 : 0.28}
                    />
                  )
                })
              })}
            </svg>

            {/* Floating crisp transfer pill over globe equator */}
            <div className="absolute inset-x-0 mx-auto flex w-fit max-w-[calc(100vw-2.5rem)] flex-wrap items-center justify-center gap-2 rounded-full bg-[#FDFDFC] px-3.5 py-2 text-[11px] text-[#163300] shadow-[0_18px_45px_rgba(0,0,0,0.35)] sm:flex-nowrap sm:gap-3 sm:px-5 sm:py-2.5 sm:text-xs">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#163300] text-[#9FE870]">
                <Icon d={ICONS.swapHorizontal} className="h-3.5 w-3.5" />
              </span>
              <span className="font-semibold text-[#45553B]">{corridor.rail}</span>
              <span className="font-mono font-extrabold tabular-nums text-[#163300]">
                {corridor.amount}
              </span>
            </div>
          </div>

          <div className="text-center md:text-right">
            <p className="inline-flex items-center gap-2.5 text-3xl font-extrabold tracking-tight text-[#F4FAEB] sm:text-5xl">
              <span>{corridor.to}</span>
              <Icon d={ICONS.arrowLeft} className="h-7 w-7 text-[#9FE870] sm:h-9 sm:w-9" />
            </p>
          </div>
        </div>

        {/* Bottom description + corridor switcher */}
        <div className="mt-10 flex flex-col gap-6 border-t border-[#33461F] pt-8 md:flex-row md:items-end md:justify-between">
          <div className="max-w-lg">
            <h2 className="text-2xl font-bold tracking-tight text-[#F4FAEB] sm:text-3xl">
              Reach US &amp; European rails on one ledger
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-[#C9E3AE] sm:text-base">
              Collect locally via ACH, Fedwire, and SEPA Instant in your legal name, then settle
              into Base USDC, EURC, or vendor payouts.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {CORRIDORS.map((item, idx) => {
              const active = idx === selected
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setSelected(idx)}
                  className={`rounded-full px-4 py-2 text-xs font-bold tracking-wide transition-colors ${
                    active
                      ? 'bg-[#9FE870] text-[#163300]'
                      : 'border border-[#33461F] bg-[#12260A] text-[#C9E3AE] hover:border-[#9FE870]/50 hover:text-[#F4FAEB]'
                  }`}
                >
                  {item.label}
                </button>
              )
            })}
          </div>
        </div>
      </div>
    </section>
  )
}
