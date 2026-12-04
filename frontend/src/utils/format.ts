/* ============================================================
   F&L utils — formatting (src/utils/format.ts)
   Money display, date display, and lifecycle predicates.
   ============================================================ */

import type { TransferRow } from '../types/money'

const CRYPTO_DECIMALS = 1_000_000
const CURRENCY_MACRO: Record<string, number> = {
  USD: 100,
  EUR: 100,
  GBP: 100,
  USDC: CRYPTO_DECIMALS,
  EURC: CRYPTO_DECIMALS,
  USDT: CRYPTO_DECIMALS,
  BRLA: CRYPTO_DECIMALS,
  ETH: CRYPTO_DECIMALS,
}

const FIAT_ISO = new Set(['USD', 'EUR', 'GBP', 'MXN', 'BRL', 'AED', 'CAD', 'SGD'])

export function macroOf(currency: string): number {
  return CURRENCY_MACRO[currency.toUpperCase()] ?? 100
}

export function toMajor(minor: number, currency: string): number {
  return minor / macroOf(currency)
}

export function money(minor: number, currency: string): string {
  const cur = (currency || 'USD').toUpperCase()
  const v = toMajor(minor, cur)
  const digits = {
    maximumFractionDigits: v < 1 && minor !== 0 ? 4 : 2,
    minimumFractionDigits: minor === 0 ? 2 : 0,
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
    t.status === 'funds_received' ||
    t.status === 'payment_submitted'
  )
}
