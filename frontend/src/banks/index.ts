import { bankAfricaRail } from './rails/bank_africa'
import { bankAuRail } from './rails/bank_au'
import { bankBrPixRail } from './rails/bank_br_pix'
import { bankChRail } from './rails/bank_ch'
import { bankCoBrebRail } from './rails/bank_co_breb'
import { bankMenaRail } from './rails/bank_mena'
import { bankMexicoRail } from './rails/bank_mexico'
import { bankSepaRail } from './rails/bank_sepa'
import { bankSwiftRail } from './rails/bank_swift'
import { bankUkRail } from './rails/bank_uk'
import { bankUsRail } from './rails/bank_us'
import { createGenericBankRail } from './helpers'
import type { BankRailDefinition } from './types'

const CANONICAL_BANKS: BankRailDefinition[] = [
  bankUsRail,
  bankSepaRail,
  bankUkRail,
  bankMenaRail,
  bankAuRail,
  bankMexicoRail,
  bankBrPixRail,
  bankCoBrebRail,
  bankAfricaRail,
  bankSwiftRail,
  bankChRail,
]

const REGISTRY = new Map<string, BankRailDefinition>()
for (const bank of CANONICAL_BANKS) {
  REGISTRY.set(bank.schema, bank)
}

export function getBankRail(schema: string): BankRailDefinition {
  const key = schema.trim().toLowerCase()
  return REGISTRY.get(key) ?? createGenericBankRail(schema)
}
