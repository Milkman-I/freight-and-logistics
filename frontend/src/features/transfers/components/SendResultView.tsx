/* ============================================================
   SendResultView — step 3 confirmation & funding instructions view.
   ============================================================ */

import { Icon, ICONS } from '../../../components/icons'
import { PillButton, StatusPill } from '../../../components/ui'
import { useCopy } from '../../../hooks/useCopy'
import type { CreateTransferResponse, RecipientRow } from '../../../types/money'

export function SendResultView({
  result,
  amount,
  srcRail,
  srcCurrency,
  dstCurrency,
  quoteSrc,
  quoteDst,
  selectedRecipient,
  onClose,
}: {
  result: CreateTransferResponse
  amount: string
  srcRail: string
  srcCurrency: string
  dstCurrency: string
  quoteSrc?: Record<string, unknown>
  quoteDst?: Record<string, unknown>
  selectedRecipient: RecipientRow | null
  onClose: () => void
}) {
  const { isCopied, copy } = useCopy()
  const fundingAddress = result.funding_address?.details?.address ?? result.funding_address?.address

  return (
    <div className="mt-6 space-y-4">
      <div className="rounded-2xl border border-moss/25 bg-spring/45 p-5">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#163300] text-[#9FE870]">
            <Icon d={ICONS.check} strokeWidth={2.5} className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <p className="text-base font-black tracking-tight text-ink">
              {result.execution_mode === 'vault_submitted'
                ? 'Payment sent successfully'
                : result.execution_mode === 'funding_address'
                  ? 'Send crypto to complete transfer'
                  : result.execution_mode === 'fiat_instructions'
                    ? 'Bank transfer instructions ready'
                    : 'Transfer recorded'}
            </p>
            <p className="text-xs text-muted">
              {result.execution_mode === 'vault_submitted'
                ? 'Signed by your MPC Vault and submitted for settlement.'
                : result.execution_mode === 'funding_address'
                  ? 'Transfer the exact amount to the deposit address below.'
                  : result.execution_mode === 'fiat_instructions'
                    ? 'Send the transfer from your bank using the details below.'
                    : `Status: ${result.transfer.status.replace(/_/g, ' ')}`}
            </p>
          </div>
        </div>

        <div className="mt-4 space-y-2 rounded-2xl border border-line bg-paper p-4 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="text-muted">You sent</span>
            <span className="font-mono font-bold text-ink">
              {String(quoteSrc?.amount ?? amount)} {srcCurrency}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-muted">Recipient gets</span>
            <span className="font-mono font-bold text-ink dark:text-lime">
              {String(quoteDst?.amount ?? '—')} {dstCurrency}
            </span>
          </div>
          {selectedRecipient?.label && (
            <div className="flex items-center justify-between gap-2">
              <span className="text-muted">Recipient</span>
              <span className="font-semibold text-ink">{selectedRecipient.label}</span>
            </div>
          )}
          <div className="flex items-center justify-between gap-2 border-t border-line pt-2">
            <span className="text-muted">Status</span>
            <StatusPill tone="ok">
              {result.execution_mode === 'vault_submitted' &&
              result.transfer.status === 'awaiting_funds'
                ? 'Submitted'
                : result.transfer.status.replace(/_/g, ' ')}
            </StatusPill>
          </div>
        </div>

        {typeof fundingAddress === 'string' && fundingAddress && (
          <div className="mt-3 rounded-2xl border border-line bg-paper p-3.5">
            <div className="flex items-center justify-between">
              <p className="text-[11px] font-bold uppercase tracking-wider text-muted">
                Send {srcCurrency} on {srcRail} to
              </p>
              <button
                type="button"
                onClick={() => void copy(fundingAddress)}
                className="text-[11px] font-bold text-moss underline dark:text-lime"
              >
                {isCopied() ? 'Copied' : 'Copy'}
              </button>
            </div>
            <p className="mt-1 break-all font-mono text-xs font-bold text-ink">{fundingAddress}</p>
          </div>
        )}

        {result.execution_mode === 'fiat_instructions' &&
          result.transfer_instructions &&
          typeof result.transfer_instructions === 'object' && (
            <div className="mt-3 space-y-1.5 rounded-2xl border border-line bg-paper p-3.5 text-xs">
              {Object.entries(result.transfer_instructions as Record<string, unknown>).map(
                ([k, v]) =>
                  v !== null && v !== undefined && v !== '' ? (
                    <div key={k} className="flex items-center justify-between gap-2">
                      <span className="capitalize text-muted">
                        {k.replace(/([A-Z])/g, ' $1').replace(/_/g, ' ')}
                      </span>
                      <span className="font-mono font-bold text-ink">{String(v)}</span>
                    </div>
                  ) : null,
              )}
            </div>
          )}
      </div>
      <PillButton onClick={onClose} className="w-full">
        Done
      </PillButton>
    </div>
  )
}
