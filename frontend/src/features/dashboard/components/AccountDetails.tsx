/* ============================================================
   Account details — real routing/account/IBAN from virtual_accounts.
   Masked until "Reveal"; one-click copy per banking field; pending refresh.
   ============================================================ */

import { useCopy } from '../../../hooks/useCopy'
import { CurrencyIcon, PillButton, SectionCard, StatusPill } from '../../../components/ui'
import { getBankRail } from '../../../banks'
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
    <div className="flex min-w-0 items-center justify-between gap-3 rounded-2xl border border-line bg-fog px-3.5 py-2.5">
      <div className="min-w-0 flex-1">
        <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-muted">{label}</p>
        <p
          className="mt-0.5 break-all font-mono text-xs font-bold text-ink"
          style={{ fontVariantNumeric: 'tabular-nums' }}
        >
          {displayValue}
        </p>
      </div>
      <button
        type="button"
        onClick={() => void copy(rawValue)}
        className="shrink-0 rounded-full border border-line bg-paper px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-moss transition-colors hover:bg-spring dark:text-lime"
      >
        {isCopied() ? 'Copied' : 'Copy'}
      </button>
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
  refreshingAccountId,
  onCheckMicroDeposits,
}: {
  accounts: VirtualAccountRow[]
  kyc: KycStatus | null
  showDetails: boolean
  onToggle: () => void
  onOpenKyc: () => void
  onRefresh?: (accountId: string) => void
  refreshingAccountId?: string | null
  onCheckMicroDeposits?: (accountId: string) => void
}) {
  const visibleAccounts = accounts.filter((a) => a.status !== 'deactivated' && a.status !== 'failed')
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
            const bankAddress =
              typeof details.bankAddress === 'string' && details.bankAddress
                ? details.bankAddress
                : null
            const rawBenAddr =
              details.beneficiaryAddress && typeof details.beneficiaryAddress === 'object'
                ? (details.beneficiaryAddress as Record<string, unknown>)
                : null
            const benAddressText = rawBenAddr
              ? [
                  rawBenAddr.street_line_1,
                  rawBenAddr.street_line_2,
                  rawBenAddr.city,
                  rawBenAddr.state,
                  rawBenAddr.postal_code,
                  rawBenAddr.country,
                ]
                  .filter((p) => typeof p === 'string' && p.trim())
                  .join(', ')
              : null
            const bankRail = getBankRail(acc.schema_in)
            const meta = bankRailInfo(acc.schema_in, acc.currency_in, acc.currency_out)
            const depositFields = bankRail.extractDepositFields(acc)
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
                        disabled={refreshingAccountId === acc.id}
                        onClick={() => onRefresh(acc.id)}
                        className="text-[11px] font-bold text-moss underline underline-offset-2 disabled:opacity-50 dark:text-lime"
                      >
                        {refreshingAccountId === acc.id ? 'Checking…' : 'Check status'}
                      </button>
                    )}
                    {showDetails && acc.status === 'active' && onCheckMicroDeposits && (
                      <button
                        type="button"
                        onClick={() => onCheckMicroDeposits(acc.id)}
                        className="text-[11px] font-bold text-muted underline underline-offset-2 hover:text-ink"
                      >
                        Deposits
                      </button>
                    )}
                    <StatusPill tone={statusTone(acc.status)}>{acc.status}</StatusPill>
                  </div>
                </div>

                {depositFields.length > 0 && (
                  <div className="mt-3 grid grid-cols-1 gap-2">
                    {depositFields.map((field) => (
                      <CopyField
                        key={field.key}
                        label={field.label}
                        rawValue={field.value}
                        displayValue={field.mask ? mask(field.value) : field.value}
                      />
                    ))}
                  </div>
                )}

                {(acc.beneficiary_name || acc.bank_name || bankAddress) && (
                  <p className="mt-2.5 text-[11px] leading-relaxed text-muted">
                    {[acc.bank_name, bankAddress, acc.beneficiary_name].filter(Boolean).join(' · ')}
                  </p>
                )}
                {showDetails && benAddressText && (
                  <p className="mt-1 text-[11px] leading-relaxed text-muted">
                    Beneficiary address: {benAddressText}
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
