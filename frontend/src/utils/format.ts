/* ============================================================
   F&L utils — formatting (src/utils/format.ts)
   Money display, date display, and lifecycle predicates.
   ============================================================ */

import type { TransferRow } from '../types/money'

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
    maximumFractionDigits: isZeroDec ? 0 : v < 1 && v !== 0 ? 4 : 2,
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
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(iso))
}

export function isSettled(t: TransferRow): boolean {
  return (
    t.status === 'settled' ||
    t.status === 'completed' ||
    t.status === 'payment_processed'
  )
}
