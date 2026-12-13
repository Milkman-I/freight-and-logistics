import { ADDRESS_REQUIRED_MSG, readDetailString } from './helpers'
import type { BankRailDefinition, DepositField } from './types'

export const bankSwiftRail: BankRailDefinition = {
  schema: 'bank_swift',
  aliases: [],
  currencies: ['USD'],
  asyncProvisioning: true,
  firstPartyOnly: false,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: true,
  knownEndorsements: ['usd_pr_bank_v1'],
  complianceNotes: [
    'Requires usd_pr_bank_v1 endorsement.',
    'Supports 1st-party and 3rd-party international SWIFT wires.',
  ],
  display: {
    symbol: '$',
    shortTitle: 'International SWIFT',
    title: 'International SWIFT (USD)',
    railLabel: 'SWIFT',
    subtitle: 'Global SWIFT wire',
    rails: ['SWIFT'],
  },
  recipientFields: [
    { key: 'swiftCode', placeholder: 'SWIFT / BIC code', mono: true },
    { key: 'account', placeholder: 'Account number / IBAN' },
    { key: 'currency', placeholder: 'Currency', options: ['USD', 'EUR', 'GBP'] },
  ],
  validateRecipient: (input) => {
    if (!input.addressComplete) return ADDRESS_REQUIRED_MSG
    if (!input.swiftCode.trim() || !input.account.trim()) {
      return 'Enter SWIFT / BIC code and account number for SWIFT wire.'
    }
    return null
  },
  buildRecipientDetails: (input) => ({
    schema: 'bank_swift',
    ...input.ownerFields,
    swiftCode: input.swiftCode.trim().toUpperCase(),
    swiftAccountNumber: input.account.trim(),
    currency: input.currency.trim().toUpperCase(),
    beneficiaryAddress: input.addressPayload,
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const fields: DepositField[] = []
    const swift = readDetailString(details, 'swiftCode')
    const account =
      acc.account_number ||
      readDetailString(details, 'swiftAccountNumber') ||
      readDetailString(details, 'accountNumber')
    const iban = acc.iban || readDetailString(details, 'IBAN')
    if (swift) fields.push({ key: 'swiftCode', label: 'SWIFT / BIC', value: swift })
    if (account) fields.push({ key: 'account', label: 'Account', value: account, mask: true })
    if (iban) fields.push({ key: 'iban', label: 'IBAN', value: iban, mask: true })
    return fields
  },
}
