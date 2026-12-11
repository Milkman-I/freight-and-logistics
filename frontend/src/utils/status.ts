/* ============================================================
   F&L utils — status tones (src/utils/status.ts)
   Maps backend status strings to a visual tone for StatusPill.
   ============================================================ */

export type Tone = 'ok' | 'warn' | 'bad' | 'neutral' | 'lime'

export const PENDING_ENDORSEMENT_STATUSES = new Set([
  'requested',
  'pending',
  'under_review',
  'processing',
  'awaiting_approval',
])

export const FAILED_ENDORSEMENT_STATUSES = new Set([
  'processing_error',
  'rejected',
  'failed',
  'revoked',
])

export function isEndorsementPending(status: string): boolean {
  return PENDING_ENDORSEMENT_STATUSES.has(status.toLowerCase())
}

export function isEndorsementFailed(status: string): boolean {
  return FAILED_ENDORSEMENT_STATUSES.has(status.toLowerCase())
}

export function statusTone(status: string): Tone {
  const s = status.toLowerCase()
  if (
    [
      'settled',
      'completed',
      'payment_processed',
      'funds_received',
      'active',
      'approved',
      'accepted',
    ].includes(s)
  ) {
    return 'ok'
  }
  if (
    [
      'failed',
      'canceled',
      'cancelled',
      'expired',
      'rejected',
      'closed',
      'deactivated',
      'revoked',
      'processing_error',
      'refund_processed',
    ].includes(s)
  ) {
    return 'bad'
  }
  if (s === 'not_started' || s === 'not_requested') return 'neutral'
  return 'warn'
}
