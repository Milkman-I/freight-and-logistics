/* ============================================================
   F&L utils — status tones (src/utils/status.ts)
   Maps backend status strings to a visual tone for StatusPill.
   ============================================================ */

export type Tone = 'ok' | 'warn' | 'bad' | 'neutral' | 'lime'

export function statusTone(status: string): Tone {
  const s = status.toLowerCase()
  if (['settled', 'completed', 'funds_received', 'active', 'approved', 'accepted'].includes(s)) {
    return 'ok'
  }
  if (['failed', 'canceled', 'cancelled', 'expired', 'rejected', 'closed'].includes(s)) {
    return 'bad'
  }
  if (s === 'not_started' || s === 'not_requested') return 'neutral'
  return 'warn'
}
