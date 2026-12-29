import type { TransferRow } from '../../types/money'

export function canShowFundingInstructions(t: TransferRow): boolean {
  if (t.status !== 'awaiting_funds' || t.direction !== 'out') return false
  if (!t.expires_at) return true
  const expiresMs = Date.parse(t.expires_at)
  return Number.isNaN(expiresMs) || expiresMs > Date.now()
}
