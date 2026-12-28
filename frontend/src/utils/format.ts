/* ============================================================
   F&L utils — formatting (src/utils/format.ts)
   Money display, date display, and lifecycle predicates.
   ============================================================ */

import type { TransferRow, WalletRow } from '../types/money'

const ZERO_DECIMAL_CURRENCIES = new Set([
  'BIF',
  'CLP',
  'GNF',
  'JPY',
  'KRW',
  'PYG',
  'RWF',
  'TZS',
  'UGX',
  'VND',
  'XAF',
  'XOF',
  'XPF',
])

const FIAT_ISO = new Set(['USD', 'EUR', 'GBP', 'MXN', 'BRL', 'AED', 'CAD', 'SGD', 'JPY', 'AUD'])

export function usdMajor(t: TransferRow): number {
  if (t.usd_equivalent !== null && t.usd_equivalent !== undefined) {
    return Number(t.usd_equivalent) || 0
  }
  return Number(t.amount) || 0
}

export function money(amount: number | string, currency: string): string {
  const cur = (currency || 'USD').toUpperCase()
  const v = Number(amount) || 0
  const isZeroDec = ZERO_DECIMAL_CURRENCIES.has(cur)
  const digits = {
    maximumFractionDigits: isZeroDec ? 0 : Math.abs(v) < 1 && v !== 0 ? 4 : 2,
    minimumFractionDigits: isZeroDec ? 0 : v === 0 ? 2 : 0,
  }
  if (FIAT_ISO.has(cur)) {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: cur,
      ...digits,
    }).format(v)
  }
  return `${new Intl.NumberFormat('en-US', digits).format(v)} ${cur}`
}

export function fmtDate(iso: string): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(d)
}

export function isSettled(t: TransferRow): boolean {
  return t.status === 'settled' || t.status === 'completed' || t.status === 'payment_processed'
}

export function monthKey(date: Date): string {
  return `${date.getFullYear()}-${date.getMonth()}`
}

export function sumSettledUsd(
  transactions: readonly TransferRow[],
  direction?: 'in' | 'out',
  sinceIso?: string,
): number {
  const sinceMs = sinceIso ? Date.parse(sinceIso) : Number.NaN
  let total = 0
  for (const t of transactions) {
    if (!isSettled(t)) continue
    if (direction && t.direction !== direction) continue
    if (!Number.isNaN(sinceMs)) {
      const createdMs = Date.parse(t.created_at)
      if (Number.isNaN(createdMs) || createdMs < sinceMs) continue
    }
    total += usdMajor(t)
  }
  return total
}

export type MonthlyCashflowSlot = {
  key: string
  label: string
  year: number
  major: number
}

export function buildMonthlyCashflow(
  transactions: readonly TransferRow[],
  anchorTs: number,
  months = 12,
): { slots: MonthlyCashflowSlot[]; max: number } {
  const fmt = new Intl.DateTimeFormat('en', { month: 'short' })
  const now = new Date(anchorTs)
  const year = now.getFullYear()
  const slots: MonthlyCashflowSlot[] = Array.from({ length: months }, (_, i) => {
    const d = new Date(year, now.getMonth() - (months - 1 - i), 1)
    return {
      key: monthKey(d),
      label: fmt.format(d),
      year: d.getFullYear(),
      major: 0,
    }
  })
  const idx = new Map(slots.map((s, i) => [s.key, i]))
  for (const t of transactions) {
    if (!isSettled(t)) continue
    const d = new Date(t.created_at)
    if (Number.isNaN(d.getTime())) continue
    const i = idx.get(monthKey(d))
    if (i !== undefined) {
      slots[i].major += (t.direction === 'in' ? 1 : -1) * usdMajor(t)
    }
  }
  const max = Math.max(...slots.map((s) => Math.abs(s.major)), 0)
  return { slots, max }
}

export function formatWalletLabel(
  wallet: Pick<WalletRow, 'kind' | 'network_family' | 'address'>,
  options?: { includeAddress?: boolean; compact?: boolean },
): string {
  if (options?.compact) {
    const label = wallet.network_family.toUpperCase()
    return options.includeAddress ? `${label} (${wallet.address.slice(0, 8)}…)` : label
  }
  const base = `External (${wallet.network_family})`
  return options?.includeAddress ? `${base} · ${wallet.address.slice(0, 8)}…` : base
}
