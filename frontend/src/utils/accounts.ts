/* ============================================================
   F&L utils — accounts (src/utils/accounts.ts)
   Virtual account naming + rail display labels across all Due schemas.
   ============================================================ */

import type { VirtualAccountRow } from '../types/money'

type RailMeta = {
  symbol: string
  shortTitle: string
  title: string
  railLabel: string
  subtitle: string
  rails: string[]
}

const RAIL_META: Record<string, RailMeta> = {
  bank_us: {
    symbol: '$',
    shortTitle: 'US Checking',
    title: 'US Checking (USD)',
    railLabel: 'ACH · Wire',
    subtitle: 'ACH & Wire · settles to Base USDC',
    rails: ['ACH', 'Wire'],
  },
  bank_sepa: {
    symbol: '€',
    shortTitle: 'European IBAN',
    title: 'European IBAN (EUR)',
    railLabel: 'SEPA Instant',
    subtitle: 'SEPA & SEPA Instant · settles to Base EURC',
    rails: ['SEPA'],
  },
  bank_uk: {
    symbol: '£',
    shortTitle: 'UK Account',
    title: 'UK Account (GBP)',
    railLabel: 'Faster Payments',
    subtitle: 'Faster Payments · settles to Base USDC',
    rails: ['Faster Payments'],
  },
  bank_mena: {
    symbol: 'د.إ',
    shortTitle: 'UAE Account',
    title: 'UAE Account (AED)',
    railLabel: 'UAE Local',
    subtitle: 'Local AED bank rail · settles to Base USDC',
    rails: ['UAE Local'],
  },
  bank_au: {
    symbol: 'A$',
    shortTitle: 'Australia',
    title: 'Australian Account (AUD)',
    railLabel: 'BSB · NPP',
    subtitle: 'BSB & NPP · settles to Base USDC',
    rails: ['AUD Local'],
  },
  bank_mexico: {
    symbol: 'MX$',
    shortTitle: 'Mexico',
    title: 'Mexico Account (MXN)',
    railLabel: 'SPEI',
    subtitle: 'SPEI CLABE · settles to Base USDC',
    rails: ['SPEI'],
  },
  bank_br_pix: {
    symbol: 'R$',
    shortTitle: 'Brazil PIX',
    title: 'Brazil PIX (BRL)',
    railLabel: 'PIX',
    subtitle: 'Instant PIX key · settles to Base USDC',
    rails: ['PIX'],
  },
  bank_co_breb: {
    symbol: 'COL$',
    shortTitle: 'Colombia',
    title: 'Colombia Account (COP)',
    railLabel: 'Bre-B',
    subtitle: 'Bre-B local rail · settles to Base USDC',
    rails: ['Bre-B'],
  },
  bank_africa: {
    symbol: '₦',
    shortTitle: 'Nigeria',
    title: 'Nigeria Account (NGN)',
    railLabel: 'NGN Local',
    subtitle: 'Local NGN rail · settles to Base USDC',
    rails: ['NGN Local'],
  },
  bank_swift: {
    symbol: '$',
    shortTitle: 'International SWIFT',
    title: 'International SWIFT (USD)',
    railLabel: 'SWIFT',
    subtitle: 'Global SWIFT wire · settles to Base USDC',
    rails: ['SWIFT'],
  },
  bank_ch: {
    symbol: 'CHF',
    shortTitle: 'Switzerland',
    title: 'Swiss Account (CHF)',
    railLabel: 'SIC · ACH',
    subtitle: 'Swiss SIC · settles to Base USDC',
    rails: ['SIC'],
  },
}

RAIL_META.bank_ae = RAIL_META.bank_mena
RAIL_META.bank_brazil = RAIL_META.bank_br_pix
RAIL_META.bank_ng = RAIL_META.bank_africa

export function bankRailInfo(schemaIn: string, currencyIn: string, currencyOut = 'USDC'): RailMeta {
  const cur = currencyIn.toUpperCase()
  const known = RAIL_META[schemaIn]
  if (known) return known
  const rail = schemaIn
    .replace(/^bank_/, '')
    .replace(/_/g, ' ')
    .toUpperCase()
  return {
    symbol: cur.slice(0, 3),
    shortTitle: `${cur} Account`,
    title: `${cur} Bank Account`,
    railLabel: rail,
    subtitle: `${rail} · settles to Base ${currencyOut}`,
    rails: [rail],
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
