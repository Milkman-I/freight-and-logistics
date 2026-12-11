/* ============================================================
   Account details — real routing/account/IBAN from virtual_accounts.
   Masked until "Reveal"; one-click copy per banking field; pending refresh.
   ============================================================ */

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
}: {
  accounts: VirtualAccountRow[]
  kyc: KycStatus | null
  showDetails: boolean
  onToggle: () => void
  onOpenKyc: () => void
  onRefresh?: (accountId: string) => void
}) {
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
            const routingAch = strDetail('routingNumberACH')
            const routingWire = strDetail('routingNumberWire')
            const routingRtp = strDetail('routingNumberRTP')
            const bankAddress = strDetail('bankAddress')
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
            const hasDedicatedUsRoutings = Boolean(routingAch || routingWire || routingRtp)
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
                  </div>
                </div>

                {(acc.routing_number || acc.account_number || hasDedicatedUsRoutings) && (
                  <div className="mt-3 grid grid-cols-1 gap-2">
                    {!hasDedicatedUsRoutings && acc.routing_number && (
                      <CopyField
                        label="Routing"
                        rawValue={acc.routing_number}
                        displayValue={mask(acc.routing_number)}
                      />
                    )}
                    {routingAch && (
                      <CopyField
                        label="ACH Routing"
                        rawValue={routingAch}
                        displayValue={mask(routingAch)}
                      />
                    )}
                    {routingWire && (
                      <CopyField
                        label={
                          routingRtp && routingRtp === routingWire
                            ? 'Wire / RTP Routing'
                            : 'Wire Routing'
                        }
                        rawValue={routingWire}
                        displayValue={mask(routingWire)}
                      />
                    )}
                    {routingRtp && routingRtp !== routingWire && (
                      <CopyField
                        label="RTP Routing"
                        rawValue={routingRtp}
                        displayValue={mask(routingRtp)}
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
                  <div className="mt-3 grid grid-cols-1 gap-2">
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
