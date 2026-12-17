/* ============================================================
   F&L utils — accounts (src/utils/accounts.ts)
   Virtual account naming + rail display labels across all Due schemas.
   ============================================================ */

import { getBankRail } from '../banks'
import type { ComplianceTask, EndorsementSummary, VirtualAccountRow } from '../types/money'
import { isEndorsementFailed, isEndorsementPending } from './status'

export function bankRailInfo(schemaIn: string, currencyIn: string, currencyOut = 'USDT') {
  const rail = getBankRail(schemaIn)
  if (rail.currencies.length > 0 || !schemaIn.trim()) {
    return rail.display
  }
  const cur = currencyIn.toUpperCase()
  return {
    ...rail.display,
    symbol: cur.slice(0, 3),
    shortTitle: `${cur} Account`,
    title: `${cur} Bank Account`,
    subtitle: `${rail.display.railLabel} · settles to ${currencyOut}`,
  }
}

const CURRENCY_FLAGS: Record<string, string> = {
  USD: 'us',
  EUR: 'eu',
  GBP: 'gb',
  AED: 'ae',
  AUD: 'au',
  MXN: 'mx',
  BRL: 'br',
  COP: 'co',
  NGN: 'ng',
  CAD: 'ca',
  CHF: 'ch',
  JPY: 'jp',
  SGD: 'sg',
  INR: 'in',
  ZAR: 'za',
  TRY: 'tr',
  BDT: 'bd',
  BOB: 'bo',
  CLP: 'cl',
  CNY: 'cn',
  CRC: 'cr',
  DKK: 'dk',
  DOP: 'do',
  EGP: 'eg',
  GHS: 'gh',
  GTQ: 'gt',
  HKD: 'hk',
  HNL: 'hn',
  IDR: 'id',
  ILS: 'il',
  JMD: 'jm',
  KES: 'ke',
  KRW: 'kr',
  MYR: 'my',
  NOK: 'no',
  NZD: 'nz',
  PHP: 'ph',
  PKR: 'pk',
  PLN: 'pl',
  SAR: 'sa',
  SEK: 'se',
  SLE: 'sl',
  THB: 'th',
  TZS: 'tz',
  UGX: 'ug',
  VND: 'vn',
  XAF: 'cm',
  XOF: 'sn',
  ZMW: 'zm',
}

const CRYPTO_SVGS: Record<string, string> = {
  USDC: '/tokens/usdc.svg',
  USDT: '/tokens/usdt.svg',
  ETH: '/tokens/eth.svg',
  EURC: '/flags/eu.svg',
  BRLA: '/flags/br.svg',
  USDG: '/flags/us.svg',
}

export function currencyFlagUrl(currency: string): string | null {
  const cur = currency.toUpperCase()
  if (CRYPTO_SVGS[cur]) return CRYPTO_SVGS[cur]
  const code = CURRENCY_FLAGS[cur]
  return code ? `/flags/${code}.svg` : null
}

export function accountName(a: VirtualAccountRow): string {
  return bankRailInfo(a.schema_in, a.currency_in, a.currency_out).title
}

export function accountRails(a: VirtualAccountRow): string[] {
  return bankRailInfo(a.schema_in, a.currency_in, a.currency_out).rails
}

export type OptionalEndorsementState = {
  code: string
  approved: boolean
  pending: boolean
  failed: boolean
  task: ComplianceTask | undefined
}

export function resolveOptionalEndorsement(
  schemaIn: string,
  requiredCodes: string[],
  endorsements: EndorsementSummary[],
  tasks: ComplianceTask[],
): OptionalEndorsementState | null {
  const code = getBankRail(schemaIn).knownEndorsements.find((c) => !requiredCodes.includes(c))
  if (!code) return null
  const entry = endorsements.find((e) => e.code === code)
  const task = tasks.find(
    (t) => t.preset_code === code && t.status !== 'approved' && t.status !== 'completed',
  )
  return {
    code,
    approved: entry?.status === 'approved',
    pending: entry !== undefined && isEndorsementPending(entry.status),
    failed: entry !== undefined && isEndorsementFailed(entry.status),
    task,
  }
}
