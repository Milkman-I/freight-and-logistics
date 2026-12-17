/* ============================================================
   WalletsSummaryCard — linked settlement wallets sidebar card on Dashboard.
   ============================================================ */

import { PillButton, SectionCard, StatusPill } from '../../../components/ui'
import { useCopy } from '../../../hooks/useCopy'
import type { WalletRow } from '../../../types/money'
import { formatWalletLabel } from '../../../utils/format'

export function WalletsSummaryCard({
  wallets,
  onOpenKyc,
}: {
  wallets: WalletRow[]
  onOpenKyc: () => void
}) {
  const { isCopied, copy } = useCopy()

  return (
    <SectionCard
      title="Linked Wallets"
      action={
        <PillButton variant="secondary" size="sm" onClick={onOpenKyc}>
          Manage
        </PillButton>
      }
    >
      {wallets.length === 0 ? (
        <p className="mt-5 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs leading-relaxed text-muted">
          No settlement wallet yet — create a 1-click Due MPC Vault or connect your 0x address on
          Setup.
        </p>
      ) : (
        <div className="mt-5 space-y-2.5">
          {wallets.map((w) => (
            <div
              key={w.id}
              className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 px-4 py-3"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-ink">{formatWalletLabel(w)}</span>
                  {w.is_primary && <StatusPill tone="ok">Primary</StatusPill>}
                </div>
                <p className="mt-0.5 truncate font-mono text-[11px] text-muted">{w.address}</p>
              </div>
              <button
                type="button"
                onClick={() => void copy(w.address, w.id)}
                className="rounded-full border border-line bg-paper px-3 py-1 text-[11px] font-bold text-ink transition-colors hover:bg-spring"
              >
                {isCopied(w.id) ? 'Copied' : 'Copy'}
              </button>
            </div>
          ))}
        </div>
      )}
    </SectionCard>
  )
}
