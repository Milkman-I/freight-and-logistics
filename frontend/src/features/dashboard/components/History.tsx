/* ============================================================
   Transactions history — real rows with search, type filter & status pills.
   ============================================================ */

import { Link } from 'react-router-dom'
import { ICONS } from '../../../components/iconPaths'
import { Icon } from '../../../components/icons'
import { EmptyState, SectionCard, Select, StatusPill } from '../../../components/ui'
import type { TransferRow } from '../../../types/money'
import { fmtDate, money } from '../../../utils/format'
import { statusTone } from '../../../utils/status'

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
  return (
    <SectionCard
      id="history"
      title="Transfers & Activity"
      action={
        <div className="flex flex-wrap items-center gap-2">
          <input
            value={query}
            onChange={(e) => onQuery(e.target.value)}
            placeholder="Filter by ID, rail…"
            className="h-11 w-44 rounded-full border border-line bg-fog px-4 text-xs text-ink outline-none placeholder:text-muted focus:border-moss focus:bg-paper"
          />
          <Select
            value={typeFilter}
            onChange={(v) => onTypeFilter(v as TypeFilter)}
            options={[
              { value: 'all', label: 'All types' },
              { value: 'in', label: 'Money in' },
              { value: 'out', label: 'Money out' },
            ]}
            className="w-36"
          />
          <Link
            to="/activity"
            className="inline-flex h-11 items-center rounded-full border border-line bg-fog px-4 text-xs font-bold text-ink transition-colors hover:bg-spring"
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
              </tr>
            </thead>
            <tbody style={{ fontVariantNumeric: 'tabular-nums' }}>
              {visible.map((t) => (
                <tr key={t.id} className="border-b border-line/60 last:border-0">
                  <td className="py-4 pr-4">
                    <div className="flex items-center gap-3">
                      <span
                        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border ${
                          t.direction === 'in'
                            ? 'border-lime/60 bg-spring text-moss dark:text-lime'
                            : 'border-line bg-fog text-muted'
                        }`}
                      >
                        <Icon
                          d={t.direction === 'in' ? ICONS.inArrow : ICONS.outArrow}
                          className="h-4 w-4"
                        />
                      </span>
                      <div className="min-w-0">
                        <p className="truncate font-bold text-ink">
                          {t.description ||
                            (t.direction === 'in' ? 'Incoming deposit' : 'Outgoing transfer')}
                        </p>
                        <p className="text-xs text-muted">
                          {fmtDate(t.created_at)}
                          {t.counterparty ? ` · ${t.counterparty}` : ''}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td className="py-4 pr-4 font-mono text-xs font-bold uppercase text-muted">
                    {t.rail ?? '—'}
                  </td>
                  <td className="py-4 pr-4">
                    <StatusPill tone={statusTone(t.status)}>
                      {t.status.replace(/_/g, ' ')}
                    </StatusPill>
                  </td>
                  <td
                    className={`py-4 text-right font-mono font-extrabold tabular-nums ${
                      t.direction === 'in' ? 'text-moss dark:text-lime' : 'text-ink'
                    }`}
                  >
                    {t.direction === 'in' ? '+' : '−'}
                    {money(t.amount_minor, t.currency)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SectionCard>
  )
}
