/* ============================================================
   BalanceHeroCard — dark-forest wallet balance card on Dashboard.
   ============================================================ */

import { PillButton } from '../../../components/ui'
import { money } from '../../../utils/format'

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
          {totalBalance}
        </p>
        <div className="mt-3 flex flex-wrap gap-2 text-xs text-[#C9E3AE]">
          {balanceEntries.length === 0 ? (
            <span>No settled wallet balances yet</span>
          ) : (
            balanceEntries.map(([c, amt]) => (
              <span
                key={c}
                className="rounded-full border border-[#33461F] bg-[#12260A] px-3 py-1 font-mono font-semibold"
              >
                {money(amt, c)}
              </span>
            ))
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
