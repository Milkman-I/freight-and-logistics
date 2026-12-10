/* ============================================================
   Account details — real routing/account/IBAN from virtual_accounts.
   Masked until "Reveal"; one-click copy per banking field; pending refresh.
   ============================================================ */

import { useState } from 'react'
import { useCopy } from '../../../hooks/useCopy'
import { CurrencyIcon, PillButton, SectionCard, StatusPill } from '../../../components/ui'
import type { VirtualAccountRow } from '../../../types/money'
import type { KycStatus } from '../../../types/user'
import { accountName, accountRails, bankRailInfo } from '../../../utils/accounts'
import { statusTone } from '../../../utils/status'

function CopyField({
  label,
  rawValue,
  displayValue,
}: {
  label: string
  rawValue: string
  displayValue: string
}) {
  const { isCopied, copy } = useCopy()

  return (
    <div className="min-w-0 flex-1 rounded-2xl border border-line bg-fog px-3.5 py-2.5">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-muted">{label}</p>
        <button
          type="button"
          onClick={() => void copy(rawValue)}
          className="text-[10px] font-bold uppercase tracking-wider text-moss hover:underline dark:text-lime"
        >
          {isCopied() ? 'Copied' : 'Copy'}
        </button>
      </div>
      <p
        className="mt-0.5 truncate font-mono text-xs font-bold text-ink"
        style={{ fontVariantNumeric: 'tabular-nums' }}
      >
        {displayValue}
      </p>
    </div>
  )
}

export function AccountDetails({
  accounts,
  kyc,
  showDetails,
  onToggle,
  onOpenKyc,
  onRefresh,
  onDelete,
  deletingId,
}: {
  accounts: VirtualAccountRow[]
  kyc: KycStatus | null
  showDetails: boolean
  onToggle: () => void
  onOpenKyc: () => void
  onRefresh?: (accountId: string) => void
  onDelete?: (accountId: string) => void
  deletingId?: string | null
}) {
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)
  const visibleAccounts = accounts.filter((a) => a.status !== 'deactivated')
  const hasAccounts = visibleAccounts.length > 0

  return (
    <SectionCard
      id="accounts"
      title="Bank Account Details"
      action={
        hasAccounts ? (
          <PillButton variant="secondary" size="sm" onClick={onToggle}>
            {showDetails ? 'Hide' : 'Reveal'}
          </PillButton>
        ) : undefined
      }
    >
      {!hasAccounts ? (
        <div className="mt-5 rounded-2xl border border-dashed border-line bg-fog/60 p-5">
          <p className="text-sm leading-relaxed text-muted">
            Your US routing + account numbers and named European IBAN are issued as soon as
            verification and wallet setup finish.
          </p>
          <PillButton onClick={onOpenKyc} className="mt-4 w-full">
            {kyc === 'approved' ? 'Set up wallets & accounts' : 'Verify identity to unlock'}
          </PillButton>
        </div>
      ) : (
        <div className="mt-5 space-y-3.5">
          {visibleAccounts.map((acc) => {
            const mask = (v: string) => (showDetails ? v : `•••• ${v.slice(-4)}`)
            const rails = accountRails(acc)
            const details = acc.details ?? {}
            const strDetail = (k: string) =>
              typeof details[k] === 'string' && details[k] ? (details[k] as string) : null
            const sortCode = strDetail('sortCode')
            const bsb = strDetail('bsb')
            const clabe = strDetail('clabe') || strDetail('CLABE')
            const pixKey = strDetail('pixKey') || strDetail('key')
            const bic = strDetail('bic') || strDetail('swiftCode') || strDetail('BIC')
            const meta = bankRailInfo(acc.schema_in, acc.currency_in, acc.currency_out)
            return (
              <div key={acc.id} className="rounded-2xl border border-line bg-fog/50 p-4">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-3">
                    <CurrencyIcon currency={acc.currency_in} fallback={meta.symbol} tone="dark" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-ink">{accountName(acc)}</p>
                      <p className="truncate text-[11px] text-muted">
                        Settles → {acc.currency_out} ({acc.rail_out})
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {acc.status === 'pending' && onRefresh && (
                      <button
                        type="button"
                        onClick={() => onRefresh(acc.id)}
                        className="text-[11px] font-bold text-moss underline underline-offset-2 dark:text-lime"
                      >
                        Refresh
                      </button>
                    )}
                    <StatusPill tone={statusTone(acc.status)}>{acc.status}</StatusPill>
                    {onDelete &&
                      (confirmDeleteId === acc.id ? (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            disabled={deletingId === acc.id}
                            onClick={() => {
                              setConfirmDeleteId(null)
                              onDelete(acc.id)
                            }}
                            className="rounded-full border border-red-300 bg-red-600 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-white transition-opacity hover:opacity-90 disabled:opacity-50"
                          >
                            {deletingId === acc.id ? '…' : 'Confirm'}
                          </button>
                          <button
                            type="button"
                            disabled={deletingId === acc.id}
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded-full border border-line bg-paper px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-muted hover:text-ink disabled:opacity-50"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          disabled={deletingId === acc.id}
                          onClick={() => setConfirmDeleteId(acc.id)}
                          aria-label={`Delete ${accountName(acc)}`}
                          className="rounded-full border border-line bg-paper px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-muted transition-colors hover:border-red-300 hover:text-red-600 disabled:opacity-50"
                        >
                          {deletingId === acc.id ? 'Deleting…' : 'Delete'}
                        </button>
                      ))}
                  </div>
                </div>

                {(acc.routing_number || acc.account_number) && (
                  <div className="mt-3 flex gap-2">
                    {acc.routing_number && (
                      <CopyField
                        label="Routing"
                        rawValue={acc.routing_number}
                        displayValue={mask(acc.routing_number)}
                      />
                    )}
                    {acc.account_number && (
                      <CopyField
                        label="Account"
                        rawValue={acc.account_number}
                        displayValue={mask(acc.account_number)}
                      />
                    )}
                  </div>
                )}

                {acc.iban && (
                  <div className="mt-3">
                    <CopyField label="IBAN" rawValue={acc.iban} displayValue={mask(acc.iban)} />
                  </div>
                )}

                {(sortCode || bsb || clabe || pixKey || bic) && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {sortCode && (
                      <CopyField
                        label="Sort Code"
                        rawValue={sortCode}
                        displayValue={mask(sortCode)}
                      />
                    )}
                    {bsb && <CopyField label="BSB" rawValue={bsb} displayValue={mask(bsb)} />}
                    {clabe && (
                      <CopyField label="CLABE" rawValue={clabe} displayValue={mask(clabe)} />
                    )}
                    {pixKey && (
                      <CopyField label="PIX Key" rawValue={pixKey} displayValue={mask(pixKey)} />
                    )}
                    {bic && (
                      <CopyField label="BIC / SWIFT" rawValue={bic} displayValue={mask(bic)} />
                    )}
                  </div>
                )}

                {(acc.beneficiary_name || acc.bank_name) && (
                  <p className="mt-2.5 truncate text-[11px] text-muted">
                    {acc.bank_name ?? ''}
                    {acc.beneficiary_name
                      ? `${acc.bank_name ? ' · ' : ''}${acc.beneficiary_name}`
                      : ''}
                  </p>
                )}

                {rails.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {rails.map((r) => (
                      <span
                        key={r}
                        className="rounded-full border border-line bg-paper px-2.5 py-0.5 text-[10px] font-bold uppercase text-muted"
                      >
                        {r}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </SectionCard>
  )
}
