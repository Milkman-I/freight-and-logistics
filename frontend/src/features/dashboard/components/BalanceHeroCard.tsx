/* ============================================================
   BalanceHeroCard — dark-forest wallet balance card on Dashboard.
   ============================================================ */

import { useState } from 'react'
import { Icon, ICONS } from '../../../components/icons'
import { PillButton } from '../../../components/ui'
import { money } from '../../../utils/format'

function formatRailBadge(rail: string): string {
  const clean = rail.trim().toLowerCase()
  if (clean === 'bnb') return 'BNB Chain'
  return clean
    .split('-')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

function splitMoneyParts(formatted: string, fallbackCurrency: string): {
  value: string
  code: string
} {
  const match = formatted.match(/^(.+?)\s+([A-Z]{2,6})$/)
  if (match) {
    return { value: match[1], code: match[2] }
  }
  return { value: formatted, code: fallbackCurrency.toUpperCase() }
}

export function BalanceHeroCard({
  settlementRail,
  settlementCurrency,
  totalBalance,
  balanceEntries,
  isVerified,
  onSendMoney,
  onOpenKyc,
}: {
  settlementRail: string
  settlementCurrency: string
  totalBalance: string
  balanceEntries: [string, number][]
  isVerified: boolean
  onSendMoney: () => void
  onOpenKyc: () => void
}) {
  const [selectedCurrency, setSelectedCurrency] = useState<string | null>(null)

  const defaultEntry =
    balanceEntries.find(([c]) => c === settlementCurrency.toUpperCase()) ?? balanceEntries[0]
  const activeEntry =
    (selectedCurrency ? balanceEntries.find(([c]) => c === selectedCurrency) : undefined) ??
    defaultEntry
  const activeCurrency = activeEntry?.[0] ?? settlementCurrency.toUpperCase()
  const rawFormatted = activeEntry ? money(activeEntry[1], activeEntry[0]) : totalBalance
  const { value: displayValue, code: displayCode } = splitMoneyParts(rawFormatted, activeCurrency)

  return (
    <div className="relative overflow-hidden rounded-[32px] border border-[#3C5623] bg-gradient-to-br from-[#1C4000] via-[#142F00] to-[#0E2200] p-7 text-[#F4FAEB] shadow-[0_18px_42px_rgba(12,26,4,0.28)]">
      <div
        aria-hidden
        className="pointer-events-none absolute -right-12 -top-12 h-48 w-48 rounded-full bg-[#9FE870]/15 blur-3xl"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#9FE870]/45 to-transparent"
      />

      <div className="relative flex h-full flex-col justify-between">
        <div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#C9E3AE]">
              Total Wallet Balance
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#9FE870]/30 bg-[#1F3F0D]/90 px-3 py-1 text-[11px] font-bold tracking-[0.02em] text-[#9FE870]">
              <span className="h-1.5 w-1.5 rounded-full bg-[#9FE870]" aria-hidden />
              {formatRailBadge(settlementRail)}
            </span>
          </div>

          <div className="mt-4 flex flex-wrap items-baseline gap-2.5">
            <p className="font-mono text-4xl font-black tracking-[-0.03em] text-[#F4FAEB] tabular-nums sm:text-[42px] sm:leading-none">
              {displayValue}
            </p>
            <span className="rounded-md bg-[#244711] px-2 py-0.5 font-mono text-sm font-bold tracking-wider text-[#9FE870]">
              {displayCode}
            </span>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-[#C9E3AE]/90">
            {balanceEntries.length === 0 ? (
              <span>
                {isVerified
                  ? 'Ready to receive · deposits settle automatically to your wallet.'
                  : 'Complete verification to activate receiving bank accounts.'}
              </span>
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
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-2.5 border-t border-[#9FE870]/15 pt-5">
          <PillButton
            variant="lime"
            size="sm"
            onClick={() => (isVerified ? onSendMoney() : onOpenKyc())}
            className="gap-1.5"
          >
            <Icon d={isVerified ? ICONS.outArrow : ICONS.userCheck} className="h-3.5 w-3.5" />
            {isVerified ? 'Send money' : 'Complete verification'}
          </PillButton>
          <button
            type="button"
            onClick={onOpenKyc}
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#3C5623] bg-[#12260A]/90 px-4 text-[11px] font-bold uppercase tracking-[0.08em] text-[#E9F5DF] transition-colors hover:border-[#9FE870]/60 hover:bg-[#1E3B0C] hover:text-[#9FE870]"
          >
            <Icon d={ICONS.inArrow} className="h-3.5 w-3.5" />
            Receive / Setup
          </button>
        </div>
      </div>
    </div>
  )
}
