/* ============================================================
   F&L utils — status tones (src/utils/status.ts)
   Maps backend status strings to a visual tone for StatusPill.
   ============================================================ */

import type { UserProfile } from '../types/user'

export type Tone = 'ok' | 'warn' | 'bad' | 'neutral' | 'lime'

const PENDING_ENDORSEMENT_STATUSES = new Set([
  'requested',
  'pending',
  'under_review',
  'processing',
  'awaiting_approval',
])

const FAILED_ENDORSEMENT_STATUSES = new Set(['processing_error', 'rejected', 'failed', 'revoked'])

const OK_STATUSES = new Set([
  'settled',
  'completed',
  'payment_processed',
  'funds_received',
  'active',
  'approved',
  'accepted',
])

const BAD_STATUSES = new Set([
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
])

export function isBlockedProfile(profile: UserProfile | null | undefined): boolean {
  return profile?.status === 'deactivated'
}

export function isEndorsementPending(status: string): boolean {
  return PENDING_ENDORSEMENT_STATUSES.has(status.toLowerCase())
}

export function isEndorsementFailed(status: string): boolean {
  return FAILED_ENDORSEMENT_STATUSES.has(status.toLowerCase())
}

export function statusTone(status: string): Tone {
  const s = status.toLowerCase()
  if (OK_STATUSES.has(s)) return 'ok'
  if (BAD_STATUSES.has(s)) return 'bad'
  if (s === 'not_started' || s === 'not_requested') return 'neutral'
  return 'warn'
}
