/* ============================================================
   Cashflow — last 12 calendar months of real settled volume.
   Empty until real money settles (no sample data).
   ============================================================ */

import { useMemo, useState } from 'react'
import { EmptyState, SectionCard } from '../../../components/ui'
import type { TransferRow } from '../../../types/money'
import { buildMonthlyCashflow, money } from '../../../utils/format'

const LIME = '#9FE870'

export function Cashflow({ transactions }: { transactions: TransferRow[] }) {
  const [anchorTs] = useState(() => Date.now())

  const flow = useMemo(() => buildMonthlyCashflow(transactions, anchorTs), [transactions, anchorTs])

  return (
    <SectionCard
      title="Net Cashflow"
      action={
        <span className="rounded-full border border-line bg-fog px-3.5 py-1 text-[11px] font-bold uppercase tracking-[0.1em] text-muted">
          Last 12 months
        </span>
      }
      className="mt-6"
    >
      {flow.max === 0 ? (
        <EmptyState text="No cashflow yet — your first settled payment will draw this chart." />
      ) : (
        <div className="mt-6 flex gap-3 pb-6">
          <div
            className="flex w-10 shrink-0 flex-col justify-between py-0.5 text-right text-[10px] font-semibold text-muted"
            style={{ height: 220 }}
          >
            {['1×', '¾', '½', '¼', '0'].map((k) => (
              <span key={k}>{k}</span>
            ))}
          </div>
          <div className="relative flex-1" style={{ height: 220 }}>
            <div
              className="absolute inset-x-0 border-t border-dashed border-lime/60"
              style={{ bottom: '92%' }}
            >
              <span className="absolute -top-3 left-2 rounded-full border border-lime/50 bg-paper px-2.5 py-0.5 text-[10px] font-bold text-moss dark:text-lime">
                Peak {money(flow.max, 'USD')}
              </span>
            </div>
            <div className="flex h-full items-end justify-between gap-1.5 sm:gap-2">
              {flow.slots.map((s) => (
                <div key={s.key} className="group flex h-full flex-1 items-end">
                  <div
                    title={`${s.label} ${s.year} · ${money(Math.abs(s.major), 'USD')}`}
                    className="w-full rounded-t-xl border-t-2 bg-gradient-to-b from-[#9FE870]/55 via-[#9FE870]/15 to-transparent transition-opacity group-hover:opacity-90"
                    style={{
                      height: `${Math.max(4, (Math.abs(s.major) / flow.max) * 90)}%`,
                      borderTopColor: s.major < 0 ? '#E5484D' : LIME,
                    }}
                  />
                </div>
              ))}
            </div>
            <div className="absolute inset-x-0 top-full mt-2 flex gap-1.5 text-[10px] font-medium text-muted sm:gap-2">
              {flow.slots.map((s) => (
                <span key={s.key} className="flex-1 text-center">
                  {s.label}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </SectionCard>
  )
}
