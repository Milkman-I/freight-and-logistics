/* ============================================================
   Transactions history — real rows with search, type filter & status pills.
   ============================================================ */

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { EmptyState, SectionCard, Select } from '../../../components/ui'
import type { TransferRow } from '../../../types/money'
import { TransferInstructionsModal } from '../../transfers/components/TransferInstructionsModal'
import { TransferRowItem } from '../../transfers/components/TransferRowItem'

export type TypeFilter = 'all' | 'in' | 'out'

export function History({
  visible,
  hasAny,
  query,
  onQuery,
  typeFilter,
  onTypeFilter,
}: {
  visible: TransferRow[]
  hasAny: boolean
  query: string
  onQuery: (v: string) => void
  typeFilter: TypeFilter
  onTypeFilter: (v: TypeFilter) => void
}) {
  const [instructionsTransfer, setInstructionsTransfer] = useState<TransferRow | null>(null)
  return (
    <SectionCard
      id="history"
      title="Transfers & Activity"
      action={
        <div className="flex w-full items-center gap-2 sm:w-auto">
          <input
            value={query}
            onChange={(e) => onQuery(e.target.value)}
            placeholder="Filter…"
            className="h-10 min-w-0 flex-1 rounded-full border border-line bg-fog px-3.5 text-xs text-ink outline-none placeholder:text-muted focus:border-moss focus:bg-paper sm:h-11 sm:w-44 sm:flex-none sm:px-4"
          />
          <Select
            value={typeFilter}
            onChange={(v) => onTypeFilter(v as TypeFilter)}
            options={[
              { value: 'all', label: 'All types' },
              { value: 'in', label: 'Money in' },
              { value: 'out', label: 'Money out' },
            ]}
            className="w-28 shrink-0 sm:w-36"
          />
          <Link
            to="/activity"
            className="inline-flex h-10 shrink-0 items-center whitespace-nowrap rounded-full border border-line bg-fog px-3 text-xs font-bold text-ink transition-colors hover:bg-spring sm:h-11 sm:px-4"
          >
            View all →
          </Link>
        </div>
      }
      className="mt-6"
    >
      {visible.length === 0 ? (
        <EmptyState
          text={
            hasAny
              ? 'Nothing matches this filter.'
              : 'No transfers yet. Incoming deposits and payouts appear here.'
          }
        />
      ) : (
        <div className="mt-5 overflow-x-auto">
          <table className="w-full min-w-[560px] text-left text-sm">
            <thead>
              <tr className="border-b border-line text-[11px] font-bold uppercase tracking-[0.12em] text-muted">
                <th className="pb-3 pr-4">Transfer</th>
                <th className="pb-3 pr-4">Rail</th>
                <th className="pb-3 pr-4">Status</th>
                <th className="pb-3 text-right">Amount</th>
                <th className="w-10 pb-3" />
              </tr>
            </thead>
            <tbody style={{ fontVariantNumeric: 'tabular-nums' }}>
              {visible.map((t) => (
                <TransferRowItem
                  key={t.id}
                  transfer={t}
                  onViewInstructions={setInstructionsTransfer}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {instructionsTransfer && (
        <TransferInstructionsModal
          transfer={instructionsTransfer}
          onClose={() => setInstructionsTransfer(null)}
        />
      )}
    </SectionCard>
  )
}
