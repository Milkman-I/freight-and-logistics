import type { VirtualAccountRow } from '../types/money'
import type { BankRailDefinition, DepositField, RecipientInput } from './types'

export const ADDRESS_REQUIRED_MSG =
  'Enter full beneficiary address (street, city, state, postal code, country).'

export function readDetailString(
  details: Record<string, unknown> | null,
  key: string,
): string | null {
  if (!details) return null
  const value = details[key]
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

export function normalizeIban(raw: string): string {
  return raw.trim().replace(/\s+/g, '').toUpperCase()
}

export function extractIbanSwiftDepositFields(
  acc: VirtualAccountRow,
  fallbackLabels?: { iban?: string; swift?: string },
): DepositField[] {
  const details = (acc.details ?? null) as Record<string, unknown> | null
  const fields: DepositField[] = []
  const iban = acc.iban || readDetailString(details, 'IBAN') || readDetailString(details, 'iban')
  const swift = readDetailString(details, 'swiftCode')
  if (iban)
    fields.push({ key: 'iban', label: fallbackLabels?.iban ?? 'IBAN', value: iban, mask: true })
  if (swift)
    fields.push({ key: 'swiftCode', label: fallbackLabels?.swift ?? 'SWIFT / BIC', value: swift })
  return fields
}

export function defaultExtractDepositFields(acc: VirtualAccountRow): DepositField[] {
  const details = acc.details as Record<string, unknown> | null
  const fields: DepositField[] = []
  const routing = acc.routing_number || readDetailString(details, 'routingNumber')
  const account = acc.account_number || readDetailString(details, 'accountNumber')
  const iban = acc.iban || readDetailString(details, 'IBAN') || readDetailString(details, 'iban')
  const swift = readDetailString(details, 'swiftCode')
  if (routing) fields.push({ key: 'routing', label: 'Routing / Code', value: routing, mask: true })
  if (account) fields.push({ key: 'account', label: 'Account Number', value: account, mask: true })
  if (iban) fields.push({ key: 'iban', label: 'IBAN', value: iban, mask: true })
  if (swift) fields.push({ key: 'swiftCode', label: 'SWIFT / BIC', value: swift })
  return fields
}

export function createGenericBankRail(schema: string): BankRailDefinition {
  const label =
    schema
      .replace(/^bank_/, '')
      .replace(/_/g, ' ')
      .toUpperCase() || 'BANK'
  return {
    schema,
    currencies: [],
    isGeneric: true,
    requiresInstitutionLookup: false,
    needsBeneficiaryAddress: false,
    knownEndorsements: [],
    display: {
      symbol: '$',
      shortTitle: `${label} Account`,
      title: `${label} Bank Account`,
      railLabel: label,
      subtitle: `${label} local bank rail`,
      rails: [label],
    },
    recipientFields: [
      { key: 'account', placeholder: 'Account number / IBAN' },
      { key: 'routing', placeholder: 'Bank / Sort / Routing code (optional)' },
    ],
    validateRecipient: (input: RecipientInput) =>
      input.account.trim() ? null : 'Enter the recipient account number or IBAN.',
    buildRecipientDetails: (input: RecipientInput) => ({
      schema: input.schema,
      ...input.ownerFields,
      accountNumber: input.account.trim(),
      ...(input.routing.trim() ? { routingNumber: input.routing.trim() } : {}),
    }),
    extractDepositFields: defaultExtractDepositFields,
  }
}
