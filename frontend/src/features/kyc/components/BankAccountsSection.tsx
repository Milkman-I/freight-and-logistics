/* ============================================================
   kyc/components/BankAccountsSection — Stage 3 available bank accounts grid.
   ============================================================ */

import { useState } from 'react'
import {
  ConfirmDialog,
  CurrencyIcon,
  SectionCard,
  Select,
  StatusPill,
} from '../../../components/ui'
import type {
  AvailableBankChannel,
  ComplianceTask,
  EndorsementSummary,
  VirtualAccountRow,
  WalletRow,
} from '../../../types/money'
import {
  type OptionalEndorsementState,
  bankRailInfo,
  resolveOptionalEndorsement,
} from '../../../utils/accounts'
import { formatWalletLabel } from '../../../utils/format'
import { isEndorsementFailed, isEndorsementPending, statusTone } from '../../../utils/status'

function isRailApproved(
  rail: AvailableBankChannel,
  endorsements: EndorsementSummary[],
): boolean {
  return (
    rail.endorsements_required.length === 0 ||
    rail.endorsements_required.every((code) =>
      endorsements.some((e) => e.code === code && e.status === 'approved'),
    )
  )
}

function taskBusyKey(task: ComplianceTask): string {
  return `task-${task.submission_id ?? task.information_request_id ?? task.kind}`
}

function OptionalEndorsementControl({
  opt,
  rail,
  busyAction,
  hasWallet,
  compact = false,
  onRequestEndorsement,
  onResumeTask,
}: {
  opt: OptionalEndorsementState | null
  rail: AvailableBankChannel | undefined
  busyAction: string | null
  hasWallet: boolean
  compact?: boolean
  onRequestEndorsement: (code: string, rail: AvailableBankChannel) => void
  onResumeTask: (task: ComplianceTask) => void
}) {
  if (!opt) return null
  const py = compact ? 'py-1' : 'py-1.5'
  if (opt.task) {
    return (
      <button
        type="button"
        onClick={() => onResumeTask(opt.task!)}
        disabled={busyAction !== null}
        className={`rounded-full border border-[#163300] bg-[#163300] px-3 ${py} text-[11px] font-bold uppercase tracking-[0.08em] text-[#9FE870] transition-opacity hover:opacity-90 disabled:pointer-events-none disabled:opacity-50`}
      >
        {busyAction === taskBusyKey(opt.task) ? 'Opening…' : 'Finish Named Check →'}
      </button>
    )
  }
  if (opt.pending) {
    return <StatusPill tone="warn">Named in review</StatusPill>
  }
  if (opt.failed) {
    return <StatusPill tone="bad">Named unavailable</StatusPill>
  }
  if (opt.approved) {
    return null
  }
  if (rail) {
    return (
      <button
        type="button"
        onClick={() => onRequestEndorsement(opt.code, rail)}
        disabled={busyAction !== null || !hasWallet}
        title={
          hasWallet
            ? 'Request a bank account in your own name'
            : 'Link an external wallet above first'
        }
        className={`rounded-full border border-line bg-paper px-3 ${py} text-[11px] font-bold uppercase tracking-[0.08em] text-muted transition-colors hover:border-moss hover:text-moss disabled:pointer-events-none disabled:opacity-50 dark:hover:border-lime dark:hover:text-lime`}
      >
        {busyAction === `endorsement-${opt.code}` ? 'Requesting…' : '+ Named IBAN'}
      </button>
    )
  }
  return <StatusPill tone="neutral">Standard account</StatusPill>
}

export function BankAccountsSection({
  wallets,
  selectedWalletId,
  onSelectWallet,
  accounts,
  availableRails,
  endorsements,
  tasks,
  busyAction,
  onOpenBankAccount,
  onRequestEndorsement,
  onResumeTask,
}: {
  wallets: WalletRow[]
  selectedWalletId: string
  onSelectWallet: (id: string) => void
  accounts: VirtualAccountRow[]
  availableRails: AvailableBankChannel[]
  endorsements: EndorsementSummary[]
  tasks: ComplianceTask[]
  busyAction: string | null
  onOpenBankAccount: (rail: AvailableBankChannel) => void
  onRequestEndorsement: (code: string, rail: AvailableBankChannel) => void
  onResumeTask: (task: ComplianceTask) => void
}) {
  const [search, setSearch] = useState('')
  const [pendingRail, setPendingRail] = useState<AvailableBankChannel | null>(null)
  const selectedWallet = wallets.find((w) => w.id === selectedWalletId)

  const opened = accounts.filter((a) => a.status !== 'failed' && a.status !== 'deactivated')
  const openable = availableRails.filter(
    (rail) =>
      !opened.some(
        (a) => a.schema_in === rail.schema_in && a.currency_in.toUpperCase() === rail.currency_in,
      ),
  )

  const q = search.trim().toLowerCase()
  const filtered = q
    ? openable.filter((rail) => {
        const meta = bankRailInfo(rail.schema_in, rail.currency_in, rail.currency_out)
        return (
          rail.currency_in.toLowerCase().includes(q) ||
          meta.shortTitle.toLowerCase().includes(q) ||
          meta.railLabel.toLowerCase().includes(q)
        )
      })
    : openable

  const pendingRailApproved = pendingRail ? isRailApproved(pendingRail, endorsements) : true

  return (
    <SectionCard
      title="Bank Accounts"
      subtitle="Open local and global receiving accounts settled automatically to your wallet."
    >
      {wallets.length === 0 ? (
        <div className="mt-5 flex flex-col gap-2 rounded-2xl border border-warning/40 bg-warning/10 p-4 sm:flex-row sm:items-center sm:gap-3">
          <StatusPill tone="warn">Wallet required</StatusPill>
          <p className="text-xs font-medium leading-relaxed text-ink">
            Link an external wallet in the <strong>Settlement Wallets</strong> section above before
            verifying or opening a bank account.
          </p>
        </div>
      ) : (
        <div className="mt-5 flex flex-col gap-3 rounded-2xl border border-line bg-fog/70 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <span className="text-xs font-bold text-ink">Settle incoming deposits to</span>
          <Select
            value={selectedWalletId}
            onChange={onSelectWallet}
            options={wallets.map((w) => ({
              value: w.id,
              label: formatWalletLabel(w, { includeAddress: true, compact: true }),
            }))}
            className="w-full sm:w-64"
          />
        </div>
      )}

      {opened.length > 0 && (
        <div className="mt-5">
          <p className="mb-2.5 text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
            Your Accounts ({opened.length})
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {opened.map((acc) => {
              const meta = bankRailInfo(acc.schema_in, acc.currency_in, acc.currency_out)
              const matchingRail = availableRails.find(
                (r) =>
                  r.schema_in === acc.schema_in && r.currency_in === acc.currency_in.toUpperCase(),
              )
              const fallbackRail: AvailableBankChannel = matchingRail ?? {
                schema_in: acc.schema_in,
                currency_in: acc.currency_in.toUpperCase(),
                currency_out: acc.currency_out,
                rail: acc.rail_out,
                endorsements_required: [],
              }
              const opt = resolveOptionalEndorsement(
                acc.schema_in,
                matchingRail?.endorsements_required ?? [],
                endorsements,
                tasks,
              )
              return (
                <div
                  key={acc.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 p-4"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <CurrencyIcon currency={acc.currency_in} fallback={meta.symbol} tone="dark" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-ink">{meta.shortTitle}</p>
                      <p className="truncate text-xs text-muted">
                        {acc.currency_in} · {meta.railLabel}
                      </p>
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-wrap items-center gap-2">
                    <OptionalEndorsementControl
                      opt={opt}
                      rail={fallbackRail}
                      busyAction={busyAction}
                      hasWallet={wallets.length > 0}
                      compact
                      onRequestEndorsement={onRequestEndorsement}
                      onResumeTask={onResumeTask}
                    />
                    <StatusPill tone={statusTone(acc.status)}>{acc.status}</StatusPill>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      <div className="mt-6 border-t border-line pt-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
            {opened.length > 0 ? 'Add another account' : 'Available currencies'}
          </p>
          {openable.length > 4 && (
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter currency or rail…"
              className="h-9 w-full rounded-full border border-line bg-fog px-3.5 text-xs text-ink outline-none placeholder:text-muted focus:border-moss focus:bg-paper sm:w-48"
            />
          )}
        </div>

        {availableRails.length === 0 ? (
          <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs text-muted">
            No receiving bank accounts are available for your country right now.
          </p>
        ) : openable.length === 0 ? (
          <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs text-muted">
            All available bank rails for your country are already open.
          </p>
        ) : filtered.length === 0 ? (
          <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs text-muted">
            No currencies match &ldquo;{search}&rdquo;.
          </p>
        ) : (
          <div className="mt-3.5 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {filtered.map((rail) => {
              const meta = bankRailInfo(rail.schema_in, rail.currency_in, rail.currency_out)
              const isPendingReview = endorsements.some(
                (e) =>
                  rail.endorsements_required.includes(e.code) && isEndorsementPending(e.status),
              )
              const failedEndorsement = endorsements.find(
                (e) => rail.endorsements_required.includes(e.code) && isEndorsementFailed(e.status),
              )
              const openTask = tasks.find(
                (t) =>
                  t.preset_code &&
                  rail.endorsements_required.includes(t.preset_code) &&
                  t.status !== 'approved' &&
                  t.status !== 'completed',
              )
              const isApproved = isRailApproved(rail, endorsements)
              const opt = resolveOptionalEndorsement(
                rail.schema_in,
                rail.endorsements_required,
                endorsements,
                tasks,
              )
              const rowKey = `${rail.schema_in}-${rail.currency_in}`
              const isBusy =
                busyAction === `rail-${rowKey}` ||
                (opt ? busyAction === `endorsement-${opt.code}` : false) ||
                (openTask ? busyAction === taskBusyKey(openTask) : false) ||
                (opt?.task ? busyAction === taskBusyKey(opt.task) : false)
              return (
                <div
                  key={rowKey}
                  className="group flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-paper p-4 transition-all duration-150 hover:border-moss/60 hover:bg-fog/50"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <CurrencyIcon currency={rail.currency_in} fallback={meta.symbol} />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-ink">
                        <span className="font-mono">{rail.currency_in}</span> · {meta.shortTitle}
                      </p>
                      <p className="truncate text-xs text-muted">
                        {meta.railLabel} → {rail.currency_out}
                        {openTask
                          ? ' · Action needed to unlock'
                          : isPendingReview
                            ? ' · Verification under review'
                            : failedEndorsement
                              ? failedEndorsement.status === 'rejected'
                                ? ' · Verification rejected'
                                : ' · Verification unavailable'
                              : !isApproved
                                ? ' · One-time verification required'
                                : ''}
                      </p>
                    </div>
                  </div>

                  {openTask ? (
                    <button
                      type="button"
                      onClick={() => onResumeTask(openTask)}
                      disabled={busyAction !== null}
                      className="shrink-0 rounded-full border border-[#163300] bg-[#163300] px-3.5 py-1.5 text-[11px] font-bold uppercase tracking-[0.08em] text-[#9FE870] transition-opacity hover:opacity-90 disabled:pointer-events-none disabled:opacity-50"
                    >
                      {isBusy ? 'Opening…' : 'Continue →'}
                    </button>
                  ) : isPendingReview ? (
                    <StatusPill tone="warn">Under review</StatusPill>
                  ) : failedEndorsement ? (
                    <StatusPill tone="bad">
                      {failedEndorsement.status === 'rejected' ? 'Rejected' : 'Unavailable'}
                    </StatusPill>
                  ) : (
                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      <OptionalEndorsementControl
                        opt={opt}
                        rail={rail}
                        busyAction={busyAction}
                        hasWallet={wallets.length > 0}
                        onRequestEndorsement={onRequestEndorsement}
                        onResumeTask={onResumeTask}
                      />
                      <button
                        type="button"
                        onClick={() => setPendingRail(rail)}
                        disabled={busyAction !== null || wallets.length === 0}
                        title={
                          wallets.length === 0 ? 'Link an external wallet above first' : undefined
                        }
                        className="rounded-full border border-line bg-fog px-3.5 py-1.5 text-[11px] font-bold uppercase tracking-[0.08em] text-ink transition-colors group-hover:border-[#163300] group-hover:bg-[#163300] group-hover:text-[#9FE870] disabled:pointer-events-none disabled:opacity-60"
                      >
                        {busyAction === `rail-${rowKey}`
                          ? 'Opening…'
                          : wallets.length === 0
                            ? 'Link wallet first'
                            : isApproved
                              ? '+ Open'
                              : 'Verify to unlock'}
                      </button>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={pendingRail !== null}
        title={
          pendingRailApproved
            ? 'Open virtual bank account?'
            : 'Start verification for this account?'
        }
        description={
          pendingRail &&
          (pendingRailApproved ? (
            <>
              Provision{' '}
              <strong className="text-ink">
                {pendingRail.currency_in} ·{' '}
                {
                  bankRailInfo(
                    pendingRail.schema_in,
                    pendingRail.currency_in,
                    pendingRail.currency_out,
                  ).shortTitle
                }
              </strong>{' '}
              settling to{' '}
              <strong className="text-ink">
                {selectedWallet
                  ? formatWalletLabel(selectedWallet, { includeAddress: true, compact: true })
                  : 'your selected wallet'}
              </strong>{' '}
              as <strong className="font-mono text-ink">{pendingRail.currency_out}</strong>?
            </>
          ) : (
            <>
              <strong className="text-ink">
                {pendingRail.currency_in} ·{' '}
                {
                  bankRailInfo(
                    pendingRail.schema_in,
                    pendingRail.currency_in,
                    pendingRail.currency_out,
                  ).shortTitle
                }
              </strong>{' '}
              requires a one-time verification check. We&apos;ll submit the request and open a short
              form in a new tab if additional details are needed.
            </>
          ))
        }
        confirmLabel={pendingRailApproved ? 'Open account' : 'Start verification'}
        busy={
          pendingRail !== null &&
          busyAction === `rail-${pendingRail.schema_in}-${pendingRail.currency_in}`
        }
        onCancel={() => setPendingRail(null)}
        onConfirm={() => {
          if (!pendingRail) return
          const rail = pendingRail
          setPendingRail(null)
          onOpenBankAccount(rail)
        }}
      />
    </SectionCard>
  )
}
