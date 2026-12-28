/* ============================================================
   TransferInstructionsModal — reopen funding instructions for an
   unexpired awaiting_funds outbound transfer.
   ============================================================ */

import { useEffect, useState } from 'react'
import { Icon, ICONS } from '../../../components/icons'
import { NoticeBanner } from '../../../components/ui'
import { getTransferFundingAddress } from '../../../services/api'
import type { CreateTransferResponse, TransferRow } from '../../../types/money'
import { SendResultView } from './SendResultView'

export function canShowFundingInstructions(t: TransferRow): boolean {
  if (t.status !== 'awaiting_funds' || t.direction !== 'out') return false
  if (!t.expires_at) return true
  const expiresMs = Date.parse(t.expires_at)
  return Number.isNaN(expiresMs) || expiresMs > Date.now()
}

export function TransferInstructionsModal({
  transfer,
  onClose,
}: {
  transfer: TransferRow
  onClose: () => void
}) {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [fundingAddress, setFundingAddress] = useState<{
    address?: string
    details?: { address?: string; schema?: string }
    source_amount?: string | null
    destination_amount?: string | null
  } | null>(null)

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    getTransferFundingAddress(transfer.id)
      .then((res) => {
        if (!cancelled) setFundingAddress(res)
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Could not load payment instructions.')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [transfer.id])

  const result: CreateTransferResponse = {
    transfer,
    execution_mode: 'funding_address',
    funding_address: fundingAddress,
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-[28px] border border-line bg-paper p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-line pb-4">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-black tracking-tight text-ink">
              <span className="h-2.5 w-2.5 rounded-full bg-moss dark:bg-lime" />
              Payment instructions
            </h2>
            <p className="mt-0.5 text-xs text-muted">
              Transfer ID: <span className="font-mono">{transfer.due_transfer_id}</span>
            </p>
          </div>
          <button
            type="button"
            aria-label="Close"
            onClick={onClose}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line text-muted transition-colors hover:bg-fog hover:text-ink"
          >
            <Icon d={ICONS.close} className="h-4 w-4" />
          </button>
        </div>

        {loading ? (
          <div className="mt-6 rounded-2xl border border-line bg-fog/50 p-6 text-center text-xs text-muted">
            Loading funding address…
          </div>
        ) : error ? (
          <NoticeBanner notice={{ kind: 'error', message: error }} className="mt-6" />
        ) : (
          <SendResultView
            result={result}
            amount={fundingAddress?.source_amount ?? String(transfer.amount)}
            srcRail={transfer.rail ?? ''}
            srcCurrency={transfer.source_currency ?? transfer.currency}
            dstCurrency={transfer.destination_currency ?? transfer.currency}
            quoteSrc={
              fundingAddress?.source_amount ? { amount: fundingAddress.source_amount } : undefined
            }
            quoteDst={
              fundingAddress?.destination_amount
                ? { amount: fundingAddress.destination_amount }
                : undefined
            }
            selectedRecipient={
              transfer.counterparty
                ? {
                    id: transfer.recipient_id ?? '',
                    user_id: transfer.user_id,
                    due_recipient_id: '',
                    label: transfer.counterparty,
                    schema: '',
                    details: {},
                    is_external: true,
                    is_active: true,
                    created_at: '',
                  }
                : null
            }
            onClose={onClose}
          />
        )}
      </div>
    </div>
  )
}
