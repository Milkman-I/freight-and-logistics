/*
  features/activity — /activity, dedicated full transfer history page with
  direction/status/currency filters, expandable transfer details, copyable IDs,
  CSV export, instant per-user cache, and background auto-sync.
*/

import { Fragment, useCallback, useMemo, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import { useNavigate } from 'react-router-dom'
import { AppRail } from '../../components/AppRail'
import { ICONS } from '../../components/iconPaths'
import { Icon } from '../../components/icons'
import {
  EmptyState,
  Kicker,
  LivePill,
  type Notice,
  NoticeBanner,
  PageLoader,
  PillButton,
  SectionCard,
  Select,
  StatusPill,
} from '../../components/ui'
import { useAutoSync } from '../../hooks/useAutoSync'
import { useCopy } from '../../hooks/useCopy'
import { ApiError, listTransfers } from '../../services/api'
import { readCache, writeCache } from '../../services/cache'
import type { TransferRow } from '../../types/money'
import { downloadCsv } from '../../utils/csv'
import { fmtDate, isSettled, money, toMajor, usdMajor } from '../../utils/format'
import { statusTone } from '../../utils/status'

type StatusGroup = 'all' | 'settled' | 'pending' | 'failed'

function matchesStatusGroup(t: TransferRow, group: StatusGroup): boolean {
  if (group === 'all') return true
  if (group === 'settled') return isSettled(t)
  const tone = statusTone(t.status)
  return group === 'failed' ? tone === 'bad' : tone === 'warn'
}

export function ActivityPage({ session }: { session: Session }) {
  const navigate = useNavigate()
  const user = session.user
  const [initialCache] = useState<TransferRow[] | null>(
    () =>
      readCache<TransferRow[]>(user.id, 'activity') ??
      readCache<{ txns?: TransferRow[] }>(user.id, 'dashboard')?.txns ??
      null,
  )

  const [txns, setTxns] = useState<TransferRow[]>(initialCache ?? [])
  const [loading, setLoading] = useState(!initialCache)
  const [notice, setNotice] = useState<Notice | null>(null)
  const [query, setQuery] = useState('')
  const [direction, setDirection] = useState<'all' | 'in' | 'out'>('all')
  const [statusGroup, setStatusGroup] = useState<StatusGroup>('all')
  const [currencyFilter, setCurrencyFilter] = useState('all')
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const { isCopied, copy } = useCopy()

  const load = useCallback(
    async (sync: boolean) => {
      try {
        const rows = await listTransfers(sync)
        setTxns(rows)
        writeCache(user.id, 'activity', rows)
      } catch (err) {
        if (
          err instanceof ApiError &&
          err.status === 409 &&
          err.code === 'onboarding_not_started'
        ) {
          setTxns([])
          writeCache(user.id, 'activity', [])
        } else {
          setNotice({
            kind: 'error',
            message: err instanceof Error ? err.message : 'Could not load transfer history.',
          })
        }
      } finally {
        setLoading(false)
      }
    },
    [user.id],
  )

  const { syncing } = useAutoSync(load, { hasCache: Boolean(initialCache) })

  const currencies = useMemo(
    () =>
      Array.from(new Set(txns.map((t) => (t.currency || '').toUpperCase()).filter(Boolean))).sort(),
    [txns],
  )

  const q = query.trim().toLowerCase()
  const filtered = useMemo(
    () =>
      txns.filter((t) => {
        if (direction !== 'all' && t.direction !== direction) return false
        if (!matchesStatusGroup(t, statusGroup)) return false
        if (currencyFilter !== 'all' && (t.currency || '').toUpperCase() !== currencyFilter) {
          return false
        }
        if (!q) return true
        return [
          t.description,
          t.counterparty,
          t.category,
          t.status,
          t.rail ?? '',
          t.id,
          t.due_transfer_id,
        ]
          .join(' ')
          .toLowerCase()
          .includes(q)
      }),
    [txns, direction, statusGroup, currencyFilter, q],
  )

  const settledInTotal = useMemo(
    () =>
      filtered
        .filter((t) => t.direction === 'in' && isSettled(t))
        .reduce((sum, t) => sum + usdMajor(t), 0),
    [filtered],
  )
  const settledOutTotal = useMemo(
    () =>
      filtered
        .filter((t) => t.direction === 'out' && isSettled(t))
        .reduce((sum, t) => sum + usdMajor(t), 0),
    [filtered],
  )

  function handleExportCsv() {
    if (filtered.length === 0) return
    downloadCsv(
      `fl-activity-${new Date().toISOString().slice(0, 10)}.csv`,
      [
        'id',
        'due_transfer_id',
        'created_at',
        'direction',
        'amount',
        'currency',
        'rail',
        'status',
        'counterparty',
        'description',
        'category',
      ],
      filtered.map((t) => [
        t.id,
        t.due_transfer_id,
        t.created_at,
        t.direction,
        toMajor(t.amount_minor, t.currency),
        t.currency,
        t.rail ?? '',
        t.status,
        t.counterparty,
        t.description,
        t.category,
      ]),
    )
  }

  if (loading) {
    return (
      <main className="min-h-screen bg-paper pb-24 text-ink md:pb-16">
        <AppRail active="history" />
        <PageLoader />
      </main>
    )
  }

  return (
    <main className="page-enter min-h-screen bg-paper pb-24 text-ink md:pb-16">
      <AppRail active="history" />

      <div className="mx-auto max-w-7xl px-5 pt-8 md:px-8">
        <div className="flex flex-col gap-5 border-b border-line pb-7 md:flex-row md:items-end md:justify-between">
          <div>
            <Kicker>Ledger &amp; Transfers</Kicker>
            <h1 className="mt-3 text-3xl font-black tracking-[-0.035em] text-ink sm:text-4xl">
              Activity
            </h1>
            <p className="mt-1.5 text-sm text-muted">
              Complete history of incoming deposits, conversions, and global payouts
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <LivePill syncing={syncing} />
            <PillButton
              variant="secondary"
              onClick={handleExportCsv}
              disabled={filtered.length === 0}
            >
              Export CSV
            </PillButton>
            <PillButton onClick={() => navigate('/app')}>Overview</PillButton>
          </div>
        </div>

        <NoticeBanner notice={notice} onDismiss={() => setNotice(null)} className="mt-5" />

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-[28px] border border-line bg-fog p-6">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
              Matching Transfers
            </p>
            <p className="mt-4 font-mono text-3xl font-extrabold tabular-nums text-ink">
              {filtered.length}
            </p>
            <p className="mt-1 text-xs text-muted">of {txns.length} total recorded</p>
          </div>

          <div className="rounded-[28px] border border-line bg-fog p-6">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
              Settled Inflow
            </p>
            <p className="mt-4 font-mono text-3xl font-extrabold tabular-nums text-moss dark:text-lime">
              ${settledInTotal.toLocaleString('en-US', { maximumFractionDigits: 2 })}
            </p>
            <p className="mt-1 text-xs text-muted">Across filtered incoming rails</p>
          </div>

          <div className="rounded-[28px] border border-line bg-fog p-6">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
              Settled Outflow
            </p>
            <p className="mt-4 font-mono text-3xl font-extrabold tabular-nums text-ink">
              ${settledOutTotal.toLocaleString('en-US', { maximumFractionDigits: 2 })}
            </p>
            <p className="mt-1 text-xs text-muted">Across filtered payouts</p>
          </div>
        </div>

        <SectionCard
          title="All Transfers"
          subtitle="Click any transfer row to inspect IDs, rails, FX rates, and fee details."
          className="mt-6"
        >
          <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-[1fr_160px_170px_160px]">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search description, counterparty, rail, ID…"
              className="h-11 rounded-full border border-line bg-fog px-4 text-sm text-ink outline-none placeholder:text-muted focus:border-moss focus:bg-paper"
            />
            <Select
              value={direction}
              onChange={(v) => setDirection(v as 'all' | 'in' | 'out')}
              options={[
                { value: 'all', label: 'All types' },
                { value: 'in', label: 'Money in' },
                { value: 'out', label: 'Money out' },
              ]}
            />
            <Select
              value={statusGroup}
              onChange={(v) => setStatusGroup(v as StatusGroup)}
              options={[
                { value: 'all', label: 'All statuses' },
                { value: 'settled', label: 'Settled' },
                { value: 'pending', label: 'Pending' },
                { value: 'failed', label: 'Failed / Canceled' },
              ]}
            />
            <Select
              value={currencyFilter}
              onChange={setCurrencyFilter}
              options={[
                { value: 'all', label: 'All currencies' },
                ...currencies.map((c) => ({ value: c, label: c })),
              ]}
            />
          </div>

          {filtered.length === 0 ? (
            <EmptyState
              text={
                txns.length > 0
                  ? 'No transfers match the active filters.'
                  : 'No transfers yet. Incoming deposits and outgoing payouts appear here automatically.'
              }
            />
          ) : (
            <div className="mt-6 overflow-x-auto">
              <table className="w-full min-w-[680px] text-left text-sm">
                <thead>
                  <tr className="border-b border-line text-[11px] font-bold uppercase tracking-[0.12em] text-muted">
                    <th className="pb-3 pr-4">Transfer</th>
                    <th className="pb-3 pr-4">Rail</th>
                    <th className="pb-3 pr-4">Status</th>
                    <th className="pb-3 pr-4">Date</th>
                    <th className="pb-3 text-right">Amount</th>
                  </tr>
                </thead>
                <tbody style={{ fontVariantNumeric: 'tabular-nums' }}>
                  {filtered.map((t) => {
                    const isOpen = expandedId === t.id
                    return (
                      <Fragment key={t.id}>
                        <tr
                          onClick={() => setExpandedId(isOpen ? null : t.id)}
                          className="cursor-pointer border-b border-line/60 transition-colors hover:bg-fog/50"
                        >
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
                                    (t.direction === 'in'
                                      ? 'Incoming deposit'
                                      : 'Outgoing transfer')}
                                </p>
                                <p className="truncate text-xs text-muted">
                                  {t.counterparty || t.category || 'Transfer'}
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
                          <td className="py-4 pr-4 text-xs text-muted">{fmtDate(t.created_at)}</td>
                          <td
                            className={`py-4 text-right font-mono font-extrabold tabular-nums ${
                              t.direction === 'in' ? 'text-moss dark:text-lime' : 'text-ink'
                            }`}
                          >
                            {t.direction === 'in' ? '+' : '−'}
                            {money(t.amount_minor, t.currency)}
                          </td>
                        </tr>

                        {isOpen && (
                          <tr className="border-b border-line bg-fog/45">
                            <td colSpan={5} className="px-4 py-4">
                              <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
                                <div className="rounded-2xl border border-line bg-paper p-3">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="text-[10px] font-bold uppercase tracking-wider text-muted">
                                      Transfer ID
                                    </span>
                                    <button
                                      type="button"
                                      onClick={() => void copy(t.id, `id-${t.id}`)}
                                      className="text-[10px] font-bold uppercase text-moss hover:underline dark:text-lime"
                                    >
                                      {isCopied(`id-${t.id}`) ? 'Copied' : 'Copy'}
                                    </button>
                                  </div>
                                  <p className="mt-1 truncate font-mono font-bold text-ink">
                                    {t.id}
                                  </p>
                                </div>

                                <div className="rounded-2xl border border-line bg-paper p-3">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="text-[10px] font-bold uppercase tracking-wider text-muted">
                                      Provider Ref
                                    </span>
                                    {t.due_transfer_id && (
                                      <button
                                        type="button"
                                        onClick={() => void copy(t.due_transfer_id, `due-${t.id}`)}
                                        className="text-[10px] font-bold uppercase text-moss hover:underline dark:text-lime"
                                      >
                                        {isCopied(`due-${t.id}`) ? 'Copied' : 'Copy'}
                                      </button>
                                    )}
                                  </div>
                                  <p className="mt-1 truncate font-mono font-bold text-ink">
                                    {t.due_transfer_id || '—'}
                                  </p>
                                </div>

                                <div className="rounded-2xl border border-line bg-paper p-3">
                                  <span className="text-[10px] font-bold uppercase tracking-wider text-muted">
                                    Currency Pair &amp; Rate
                                  </span>
                                  <p className="mt-1 font-mono font-bold text-ink">
                                    {t.source_currency || t.currency} →{' '}
                                    {t.destination_currency || t.currency}
                                    {t.fx_rate ? ` @ ${t.fx_rate}` : ''}
                                  </p>
                                </div>

                                <div className="rounded-2xl border border-line bg-paper p-3">
                                  <span className="text-[10px] font-bold uppercase tracking-wider text-muted">
                                    Fee &amp; Category
                                  </span>
                                  <p className="mt-1 font-bold text-ink">
                                    {t.fee_minor ? money(t.fee_minor, t.currency) : 'No fee'} ·{' '}
                                    {t.category || 'transfer'}
                                  </p>
                                </div>
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </SectionCard>
      </div>
    </main>
  )
}
