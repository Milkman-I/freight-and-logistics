import { ADDRESS_REQUIRED_MSG, readDetailString } from './helpers'
import type { BankRailDefinition, DepositField } from './types'

export const bankMenaRail: BankRailDefinition = {
  schema: 'bank_mena',
  aliases: ['bank_ae'],
  currencies: ['AED'],
  asyncProvisioning: true,
  firstPartyOnly: false,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: true,
  knownEndorsements: ['aed_bank_v1'],
  complianceNotes: [
    'Requires aed_bank_v1 endorsement.',
    'UAE-resident individuals & UAE mainland companies are ineligible.',
    'UAE free-zone entities (FZE, FZCO, FZ LLC, DIFC, ADGM) require LICENSE + aeBusinessTradeLicenseV1.',
    'Virtual accounts provision asynchronously.',
  ],
  display: {
    symbol: 'د.إ',
    shortTitle: 'UAE Account',
    title: 'UAE Account (AED)',
    railLabel: 'UAE Local',
    subtitle: 'Local AED bank rail · settles to Base USDC',
    rails: ['UAE Local'],
  },
  recipientFields: [{ key: 'iban', placeholder: 'IBAN (e.g. AE07...)' }],
  validateRecipient: (input) => {
    if (input.schema === 'bank_mena' && !input.addressComplete) return ADDRESS_REQUIRED_MSG
    return input.iban.trim() ? null : 'Enter a valid IBAN.'
  },
  buildRecipientDetails: (input) => ({
    schema: input.schema,
    ...input.ownerFields,
    IBAN: input.iban.trim().replace(/\s+/g, '').toUpperCase(),
    ...(input.schema === 'bank_mena' ? { beneficiaryAddress: input.addressPayload } : {}),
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
