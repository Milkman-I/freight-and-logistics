import { bankAfricaRail } from './bank_africa'
import { bankAuRail } from './bank_au'
import { bankBrPixRail } from './bank_br_pix'
import { bankChRail } from './bank_ch'
import { bankCoBrebRail } from './bank_co_breb'
import { bankMenaRail } from './bank_mena'
import { bankMexicoRail } from './bank_mexico'
import { bankSepaRail } from './bank_sepa'
import { bankSwiftRail } from './bank_swift'
import { bankUkRail } from './bank_uk'
import { bankUsRail } from './bank_us'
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
  for (const alias of bank.aliases) {
    REGISTRY.set(alias, bank)
  }
}

export function getBankRail(schema: string): BankRailDefinition {
  const key = schema.trim().toLowerCase()
  return REGISTRY.get(key) ?? createGenericBankRail(schema)
}

export type {
  BankRailDefinition,
  DepositField,
  DisplayMeta,
  RecipientFieldSpec,
  RecipientInput,
} from './types'
