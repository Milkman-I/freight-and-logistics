/* ============================================================
   BalanceHeroCard — clean flat wallet balance card on Dashboard.
   Displays only the configured default settlement coin & chain.
   ============================================================ */

import { Icon, ICONS } from '../../../components/icons'
import { PillButton } from '../../../components/ui'

function formatRailBadge(rail: string): string {
  const clean = rail.trim().toLowerCase()
  if (clean === 'bnb') return 'BNB Chain'
  return clean
    .split('-')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

function splitMoneyParts(
  formatted: string,
  fallbackCurrency: string,
): { value: string; code: string } {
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
  isVerified,
  onSendMoney,
  onOpenKyc,
}: {
  settlementRail: string
  settlementCurrency: string
  totalBalance: string
  isVerified: boolean
  onSendMoney: () => void
  onOpenKyc: () => void
}) {
  const { value: displayValue, code: displayCode } = splitMoneyParts(
    totalBalance,
    settlementCurrency,
  )

  return (
    <div className="rounded-[28px] border border-line bg-[#163300] p-6 text-[#F4FAEB] dark:bg-fog dark:text-ink">
      <div className="flex h-full flex-col justify-between">
        <div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-[11px] font-bold uppercase tracking-[0.14em] text-[#C9E3AE] dark:text-muted">
              Total Wallet Balance
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-[#244711] px-3 py-1 text-[11px] font-bold text-[#9FE870] dark:border-line dark:bg-paper dark:text-lime">
              <span className="h-1.5 w-1.5 rounded-full bg-[#9FE870]" aria-hidden />
              {formatRailBadge(settlementRail)}
            </span>
          </div>

          <div className="mt-4 flex flex-wrap items-baseline gap-2">
            <p className="font-sans text-4xl font-black tracking-[-0.03em] tabular-nums sm:text-[42px] sm:leading-none">
              {displayValue}
            </p>
            <span className="text-lg font-bold tracking-tight text-[#9FE870] dark:text-lime">
              {displayCode}
            </span>
          </div>

          <p className="mt-3 text-xs text-[#C9E3AE] dark:text-muted">
            {isVerified
              ? 'Ready to receive · deposits settle automatically to your wallet.'
              : 'Complete verification to activate receiving bank accounts.'}
          </p>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-2.5 border-t border-white/10 pt-5 dark:border-line">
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
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-white/15 bg-[#12260A] px-4 text-[11px] font-bold uppercase tracking-[0.08em] text-[#E9F5DF] transition-colors hover:border-[#9FE870] hover:text-[#9FE870] dark:border-line dark:bg-paper dark:text-ink dark:hover:border-lime dark:hover:text-lime"
          >
            <Icon d={ICONS.inArrow} className="h-3.5 w-3.5" />
            Receive / Setup
          </button>
        </div>
      </div>
    </div>
  )
}
