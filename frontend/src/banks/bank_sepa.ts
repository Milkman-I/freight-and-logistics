import { readDetailString } from './helpers'
import type { BankRailDefinition, DepositField } from './types'

export const bankSepaRail: BankRailDefinition = {
  schema: 'bank_sepa',
  aliases: [],
  currencies: ['EUR'],
  asyncProvisioning: false,
  firstPartyOnly: false,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: ['eur_va_named_v1'],
  complianceNotes: [
    'Optional eur_va_named_v1 endorsement unlocks named EUR IBANs (otherwise Due-named).',
    'Supports 1st-party and 3rd-party SEPA & SEPA Instant pay-ins.',
  ],
  display: {
    symbol: '€',
    shortTitle: 'European IBAN',
    title: 'European IBAN (EUR)',
    railLabel: 'SEPA Instant',
    subtitle: 'SEPA & SEPA Instant · settles to Base EURC',
    rails: ['SEPA'],
  },
  recipientFields: [{ key: 'iban', placeholder: 'IBAN (e.g. DE89370400440532013000)' }],
  validateRecipient: (input) => (input.iban.trim() ? null : 'Enter a valid IBAN.'),
  buildRecipientDetails: (input) => ({
    schema: 'bank_sepa',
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
