/* ============================================================
   BalanceHeroCard — wallet balance card matching SectionCard/StatCard tokens.
   Displays only the configured default settlement coin & chain.
   ============================================================ */

import { Icon, ICONS } from '../../../components/icons'
import { PillButton } from '../../../components/ui'

function formatRailBadge(rail: string): string {
  const clean = rail.trim().toLowerCase()
  if (clean === 'bnb') return 'BNB Chain'
  if (clean === 'avax' || clean === 'avalanche') return 'Avalanche'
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
    <div className="rounded-2xl border border-line bg-paper p-6 text-ink">
      <div className="flex h-full flex-col justify-between">
        <div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
              Total Wallet Balance
            </span>
            <span className="rounded-full border border-line bg-fog px-3 py-1 text-[11px] font-bold text-muted">
              {formatRailBadge(settlementRail)}
            </span>
          </div>

          <div className="mt-4 flex flex-wrap items-baseline gap-2">
            <p className="font-sans text-3xl font-extrabold tracking-tight text-ink tabular-nums sm:text-4xl">
              {displayValue}
            </p>
            <span className="text-base font-bold text-muted">{displayCode}</span>
          </div>

          <p className="mt-2 text-xs text-muted">
            {isVerified
              ? 'Ready to receive · deposits settle automatically to your wallet.'
              : 'Complete verification to activate receiving bank accounts.'}
          </p>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-2.5 border-t border-line pt-5">
          <PillButton
            size="sm"
            onClick={() => (isVerified ? onSendMoney() : onOpenKyc())}
            className="gap-1.5"
          >
            <Icon d={isVerified ? ICONS.outArrow : ICONS.userCheck} className="h-3.5 w-3.5" />
            {isVerified ? 'Send money' : 'Complete verification'}
          </PillButton>
          <PillButton variant="secondary" size="sm" onClick={onOpenKyc} className="gap-1.5">
            <Icon d={ICONS.inArrow} className="h-3.5 w-3.5" />
            Receive / Setup
          </PillButton>
        </div>
      </div>
    </div>
  )
}
