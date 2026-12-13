import { readDetailString } from './helpers'
import type { BankRailDefinition, DepositField } from './types'

export const bankChRail: BankRailDefinition = {
  schema: 'bank_ch',
  aliases: [],
  currencies: ['CHF'],
  asyncProvisioning: false,
  firstPartyOnly: true,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: ['chf_bank_v1'],
  complianceNotes: [
    'Requires chf_bank_v1 endorsement.',
    'First-party pay-ins only (Due-named virtual accounts).',
  ],
  display: {
    symbol: 'CHF',
    shortTitle: 'Switzerland',
    title: 'Swiss Account (CHF)',
    railLabel: 'SIC · ACH',
    subtitle: 'Swiss SIC · settles to Base USDC',
    rails: ['SIC'],
  },
  recipientFields: [{ key: 'iban', placeholder: 'Swiss IBAN (e.g. CH93...)' }],
  validateRecipient: (input) => (input.iban.trim() ? null : 'Enter a valid Swiss IBAN.'),
  buildRecipientDetails: (input) => ({
    schema: 'bank_ch',
    ...input.ownerFields,
    IBAN: input.iban.trim().replace(/\s+/g, '').toUpperCase(),
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const fields: DepositField[] = []
    const iban = acc.iban || readDetailString(details, 'IBAN') || readDetailString(details, 'iban')
    const swift = readDetailString(details, 'swiftCode')
    if (iban) fields.push({ key: 'iban', label: 'IBAN', value: iban, mask: true })
    if (swift) fields.push({ key: 'swiftCode', label: 'SWIFT / BIC', value: swift })
    return fields
  },
}
