import type { VirtualAccountRow } from '../types/money'

export type DisplayMeta = {
  symbol: string
  shortTitle: string
  title: string
  railLabel: string
  subtitle: string
  rails: string[]
}

export type DepositField = {
  key: string
  label: string
  value: string
  mask?: boolean
}

type RecipientFieldKey = 'routing' | 'account' | 'iban' | 'swiftCode' | 'currency'

export type RecipientFieldSpec = {
  key: RecipientFieldKey
  placeholder: string
  mono?: boolean
  options?: string[]
}

export type RecipientInput = {
  schema: string
  ownerFields: Record<string, unknown>
  displayName: string
  routing: string
  account: string
  iban: string
  swiftCode: string
  currency: string
  addressPayload: Record<string, string>
  addressComplete: boolean
}

export interface BankRailDefinition {
  schema: string
  currencies: string[]
  isGeneric?: boolean
  requiresInstitutionLookup: boolean
  defaultInstitutionCountry?: string
  institutionCountryOptions?: { value: string; label: string }[]
  needsBeneficiaryAddress: boolean
  knownEndorsements: string[]
  display: DisplayMeta
  recipientFields: RecipientFieldSpec[]
  validateRecipient: (input: RecipientInput) => string | null
  buildRecipientDetails: (input: RecipientInput) => Record<string, unknown>
  extractDepositFields: (acc: VirtualAccountRow) => DepositField[]
}
