/* ============================================================
   F&L utils — accounts (src/utils/accounts.ts)
   Virtual account naming + rail display labels.
   ============================================================ */

import type { VirtualAccountRow } from '../types/money'

export function accountName(a: VirtualAccountRow): string {
  if (a.schema_in === 'bank_us') return 'US Checking (USD)'
  if (a.schema_in === 'bank_sepa') return 'European IBAN (EUR)'
  if (a.schema_in === 'bank_uk') return 'UK Account (GBP)'
  return `${a.currency_in} Account`
}

export function accountRails(a: VirtualAccountRow): string[] {
  if (a.schema_in === 'bank_us') return ['ACH', 'Wire']
  if (a.schema_in === 'bank_sepa') return ['SEPA']
  if (a.schema_in === 'bank_uk') return ['Faster Payments']
  return a.schema_in ? [a.schema_in] : []
}
