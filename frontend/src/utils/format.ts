/* ============================================================
   F&L utils — formatting (src/utils/format.ts)
   Money display, date display, and lifecycle predicates.
   ============================================================ */

import type { TransferRow } from '../types/money'

const STABLECOIN_MACRO = 1_000_000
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

const CURRENCY_MACRO: Record<string, number> = {
  USD: 100,
  EUR: 100,
  GBP: 100,
  USDC: STABLECOIN_MACRO,
  EURC: STABLECOIN_MACRO,
  USDT: STABLECOIN_MACRO,
  BRLA: STABLECOIN_MACRO,
  ETH: 1e18,
}

const FIAT_ISO = new Set(['USD', 'EUR', 'GBP', 'MXN', 'BRL', 'AED', 'CAD', 'SGD', 'JPY', 'AUD'])

export function macroOf(currency: string): number {
  const code = currency.toUpperCase()
  if (ZERO_DECIMAL_CURRENCIES.has(code)) return 1
  return CURRENCY_MACRO[code] ?? 100
}

export function toMajor(minor: number, currency: string): number {
  return minor / macroOf(currency)
}

export function usdMajor(t: TransferRow): number {
  if (t.usd_equivalent_minor !== null && t.usd_equivalent_minor !== undefined) {
    return t.usd_equivalent_minor / 100
  }
  return toMajor(t.amount_minor, t.currency)
}

export function money(minor: number, currency: string): string {
  const cur = (currency || 'USD').toUpperCase()
  const v = toMajor(minor, cur)
  const isZeroDec = ZERO_DECIMAL_CURRENCIES.has(cur)
  const digits = {
    maximumFractionDigits: isZeroDec ? 0 : v < 1 && minor !== 0 ? 4 : 2,
    minimumFractionDigits: isZeroDec ? 0 : minor === 0 ? 2 : 0,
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
