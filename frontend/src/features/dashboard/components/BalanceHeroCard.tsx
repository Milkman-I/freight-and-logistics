/* ============================================================
   BalanceHeroCard — dark-forest wallet balance card on Dashboard.
   ============================================================ */

import { useState } from 'react'
import { PillButton } from '../../../components/ui'
import { money } from '../../../utils/format'

const DEFAULT_CURRENCY_ORDER = ['USDC', 'EURC', 'USD']

export function BalanceHeroCard({
  settlementRail,
  totalBalance,
  balanceEntries,
  isVerified,
  onSendMoney,
  onOpenKyc,
}: {
  settlementRail: string
  totalBalance: string
  balanceEntries: [string, number][]
  isVerified: boolean
  onSendMoney: () => void
  onOpenKyc: () => void
}) {
  const [selectedCurrency, setSelectedCurrency] = useState<string | null>(null)

  const defaultEntry =
    DEFAULT_CURRENCY_ORDER.map((code) => balanceEntries.find(([c]) => c === code)).find(Boolean) ??
    balanceEntries[0]
  const activeEntry =
    (selectedCurrency ? balanceEntries.find(([c]) => c === selectedCurrency) : undefined) ??
    defaultEntry
  const displayBalance = activeEntry ? money(activeEntry[1], activeEntry[0]) : totalBalance
  return (
    <div className="relative overflow-hidden rounded-[32px] border border-[#33461F] bg-[#163300] p-7 text-[#F4FAEB]">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(60% 70% at 95% 0%, rgba(159,232,112,0.2) 0%, rgba(22,51,0,0) 70%)',
        }}
      />
      <div className="relative">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#C9E3AE]">
            Total Wallet Balance
          </span>
          <span className="rounded-full bg-[#244711] px-3 py-1 text-[11px] font-bold text-[#9FE870]">
            {settlementRail}
          </span>
        </div>
        <p className="mt-3 font-mono text-3xl font-extrabold tracking-tight text-[#F4FAEB] tabular-nums sm:text-4xl">
          {displayBalance}
        </p>
        <div className="mt-3 flex flex-wrap gap-2 text-xs text-[#C9E3AE]">
          {balanceEntries.length === 0 ? (
            <span>No settled wallet balances yet</span>
          ) : (
            balanceEntries.map(([c, amt]) => {
              const isSelected = activeEntry?.[0] === c
              return (
                <button
                  key={c}
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => setSelectedCurrency(c)}
                  className={`rounded-full border px-3 py-1 font-mono font-semibold transition-colors ${
                    isSelected
                      ? 'border-[#9FE870]/70 bg-[#244711] text-[#F4FAEB]'
                      : 'border-[#33461F] bg-[#12260A] text-[#C9E3AE] hover:border-[#9FE870]/50'
                  }`}
                >
                  {money(amt, c)}
                </button>
              )
            })
          )}
        </div>
        <div className="mt-6 flex flex-wrap gap-2.5">
          <PillButton
            variant="lime"
            size="sm"
            onClick={() => (isVerified ? onSendMoney() : onOpenKyc())}
          >
            {isVerified ? 'Send money' : 'Complete verification'}
          </PillButton>
          <button
            type="button"
            onClick={onOpenKyc}
            className="inline-flex h-9 items-center rounded-full border border-[#33461F] bg-[#12260A] px-4 text-[11px] font-bold uppercase tracking-[0.08em] text-[#E9F5DF] transition-colors hover:border-[#9FE870]/60"
          >
            Add money / Setup
          </button>
        </div>
      </div>
    </div>
  )
}
