/*
  features/activity — /activity, dedicated full transfer history page with
  direction/status/currency filters, expandable transfer details, copyable IDs,
  CSV export, and instant per-user cache.
*/

import { Fragment, useCallback, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AppRail } from '../../components/layout/AppRail'
import {
  EmptyState,
  Kicker,
  type Notice,
  PillButton,
  SectionCard,
  Select,
  useNoticeToast,
} from '../../components/ui'
import { useCopy } from '../../hooks/useCopy'
import { useRefresh } from '../../hooks/useRefresh'
import {
  getRfiLink,
  getSubmissionLink,
  isOnboardingNotStartedError,
  listTransferInformationRequests,
  listTransfers,
} from '../../services/api'
import type { AuthSession } from '../../services/auth'
import { readCache, writeCache } from '../../services/cache'
import type { TransferInformationRequest, TransferRow } from '../../types/money'
import { downloadCsv } from '../../utils/csv'
import { isSettled, money, sumSettledUsd } from '../../utils/format'
import { statusTone } from '../../utils/status'
import { openExternalUrl } from '../../utils/url'
import { TransferInstructionsModal } from '../transfers/components/TransferInstructionsModal'
import { TransferRowItem } from '../transfers/components/TransferRowItem'

type StatusGroup = 'all' | 'settled' | 'pending' | 'failed'

function matchesStatusGroup(t: TransferRow, group: StatusGroup): boolean {
  if (group === 'all') return true
  if (group === 'settled') return isSettled(t)
  const tone = statusTone(t.status)
  return group === 'failed' ? tone === 'bad' : tone === 'warn'
}

export function ActivityPage({ session }: { session: AuthSession }) {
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
  useNoticeToast(notice, () => setNotice(null))
  const [query, setQuery] = useState('')
  const [direction, setDirection] = useState<'all' | 'in' | 'out'>('all')
  const [statusGroup, setStatusGroup] = useState<StatusGroup>('all')
  const [currencyFilter, setCurrencyFilter] = useState('all')
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [instructionsTransfer, setInstructionsTransfer] = useState<TransferRow | null>(null)
  const [rfisByTransferId, setRfisByTransferId] = useState<
    Record<string, TransferInformationRequest[]>
  >({})
  const [loadingRfiTransferId, setLoadingRfiTransferId] = useState<string | null>(null)
  const [openingRfiId, setOpeningRfiId] = useState<string | null>(null)
  const { isCopied, copy } = useCopy()

  const handleToggleTransfer = useCallback(
    async (t: TransferRow) => {
      if (expandedId === t.id) {
        setExpandedId(null)
        return
      }
      setExpandedId(t.id)
      const needsRfiCheck = t.status === 'manual_review' || t.status === 'action_required'
      if (!needsRfiCheck || rfisByTransferId[t.id] !== undefined) return
      setLoadingRfiTransferId(t.id)
      try {
        const items = await listTransferInformationRequests(t.id)
        setRfisByTransferId((prev) => ({ ...prev, [t.id]: items }))
      } catch {
        setNotice({
          kind: 'error',
          message: 'Could not load information requests. Collapse and reopen to retry.',
        })
      } finally {
        setLoadingRfiTransferId((curr) => (curr === t.id ? null : curr))
      }
    },
    [expandedId, rfisByTransferId],
  )

  const handleCompleteRfi = useCallback(async (rfi: TransferInformationRequest) => {
    const key = rfi.id ?? rfi.submission_id ?? ''
    setOpeningRfiId(key)
    try {
      const res = rfi.submission_id
        ? await getSubmissionLink(rfi.submission_id)
        : rfi.id
          ? await getRfiLink(rfi.id)
          : null
      if (res?.url) {
        if (!openExternalUrl(res.url)) {
          setNotice({
            kind: 'error',
            message: 'Browser blocked the verification popup. Please allow popups and try again.',
          })
        }
      }
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not open verification form.',
      })
    } finally {
      setOpeningRfiId((curr) => (curr === key ? null : curr))
    }
  }, [])

  const load = useCallback(async () => {
    try {
      const rows = await listTransfers()
      setTxns(rows)
      writeCache(user.id, 'activity', rows)
    } catch (err) {
      if (isOnboardingNotStartedError(err)) {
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
  }, [user.id])

  useRefresh(load)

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

  const settledInTotal = useMemo(() => sumSettledUsd(filtered, 'in'), [filtered])
  const settledOutTotal = useMemo(() => sumSettledUsd(filtered, 'out'), [filtered])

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
        Number(t.amount) || 0,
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
        <div className="mx-auto max-w-7xl px-5 pt-8 md:px-8">
          <div className="border-b border-line pb-7">
            <div className="h-5 w-32 animate-pulse rounded-full bg-fog" />
            <div className="mt-3 h-9 w-40 animate-pulse rounded-xl bg-fog" />
            <div className="mt-2 h-4 w-72 animate-pulse rounded-full bg-fog" />
          </div>
          <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="h-28 animate-pulse rounded-2xl border border-line bg-fog/60" />
            <div className="h-28 animate-pulse rounded-2xl border border-line bg-fog/60" />
            <div className="h-28 animate-pulse rounded-2xl border border-line bg-fog/60" />
          </div>
          <div className="mt-6 h-64 animate-pulse rounded-2xl border border-line bg-fog/60" />
        </div>
      </main>
    )
  }

  return (
    <main className="min-h-screen bg-paper pb-24 text-ink md:pb-16">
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

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-2xl border border-line bg-fog p-6">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
              Matching Transfers
            </p>
            <p className="mt-4 font-mono text-3xl font-extrabold tabular-nums text-ink">
              {filtered.length}
            </p>
            <p className="mt-1 text-xs text-muted">of {txns.length} total recorded</p>
          </div>

          <div className="rounded-2xl border border-line bg-fog p-6">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
              Settled Inflow
            </p>
            <p className="mt-4 font-mono text-3xl font-extrabold tabular-nums text-moss dark:text-lime">
              ${settledInTotal.toLocaleString('en-US', { maximumFractionDigits: 2 })}
            </p>
            <p className="mt-1 text-xs text-muted">Across filtered incoming rails</p>
          </div>

          <div className="rounded-2xl border border-line bg-fog p-6">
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
          <div className="mt-5 grid grid-cols-3 gap-2 sm:grid-cols-2 sm:gap-3 lg:grid-cols-[1fr_160px_170px_160px]">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search description, counterparty, rail, ID…"
              className="col-span-3 h-11 min-w-0 rounded-full border border-line bg-fog px-4 text-sm text-ink outline-none placeholder:text-muted focus:border-moss focus:bg-paper sm:col-span-2 lg:col-span-1"
            />
            <Select
              value={direction}
              onChange={(v) => setDirection(v as 'all' | 'in' | 'out')}
              options={[
                { value: 'all', label: 'Types' },
                { value: 'in', label: 'Money in' },
                { value: 'out', label: 'Money out' },
              ]}
            />
            <Select
              value={statusGroup}
              onChange={(v) => setStatusGroup(v as StatusGroup)}
              options={[
                { value: 'all', label: 'Status' },
                { value: 'settled', label: 'Settled' },
                { value: 'pending', label: 'Pending' },
                { value: 'failed', label: 'Failed / Canceled' },
              ]}
            />
            <Select
              value={currencyFilter}
              onChange={setCurrencyFilter}
              options={[
                { value: 'all', label: 'Currency' },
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
                    <th className="w-10 pb-3" />
                  </tr>
                </thead>
                <tbody style={{ fontVariantNumeric: 'tabular-nums' }}>
                  {filtered.map((t) => {
                    const isOpen = expandedId === t.id
                    const transferRfis = rfisByTransferId[t.id] ?? []
                    const isLoadingRfis = loadingRfiTransferId === t.id
                    return (
                      <Fragment key={t.id}>
                        <TransferRowItem
                          transfer={t}
                          showDateColumn
                          onClick={() => void handleToggleTransfer(t)}
                          onViewInstructions={setInstructionsTransfer}
                        />

                        {isOpen && (
                          <tr className="border-b border-line bg-fog/45">
                            <td colSpan={6} className="px-4 py-4">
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
                                    {Number(t.fee) ? money(t.fee, t.currency) : 'No fee'} ·{' '}
                                    {t.category || 'transfer'}
                                  </p>
                                </div>
                              </div>

                              {(isLoadingRfis || transferRfis.length > 0) && (
                                <div className="mt-3 space-y-2">
                                  {isLoadingRfis ? (
                                    <div className="rounded-2xl border border-line bg-paper px-4 py-3 text-xs text-muted">
                                      Checking compliance review details…
                                    </div>
                                  ) : (
                                    transferRfis.map((rfi) => (
                                      <div
                                        key={rfi.id}
                                        className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300/60 bg-amber-50/70 px-4 py-3 text-xs dark:border-amber-500/30 dark:bg-amber-950/30"
                                      >
                                        <div className="min-w-0">
                                          <p className="font-bold text-ink">
                                            Compliance review ({rfi.status.replace(/_/g, ' ')})
                                          </p>
                                          <p className="mt-0.5 text-muted">
                                            {rfi.reason ||
                                              'Additional verification is required to release this transfer.'}
                                          </p>
                                        </div>
                                        {rfi.status === 'requested' &&
                                          (rfi.submission_id || rfi.id) && (
                                            <button
                                              type="button"
                                              onClick={() => void handleCompleteRfi(rfi)}
                                              disabled={openingRfiId !== null}
                                              className="shrink-0 rounded-full border border-[#163300] bg-[#163300] px-3.5 py-1.5 text-[11px] font-bold uppercase tracking-[0.08em] text-[#9FE870] transition-opacity hover:opacity-90 disabled:pointer-events-none disabled:opacity-50"
                                            >
                                              {openingRfiId === rfi.id
                                                ? 'Opening…'
                                                : 'Complete verification →'}
                                            </button>
                                          )}
                                      </div>
                                    ))
                                  )}
                                </div>
                              )}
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
      {instructionsTransfer && (
        <TransferInstructionsModal
          transfer={instructionsTransfer}
          onClose={() => setInstructionsTransfer(null)}
        />
      )}
    </main>
  )
}
