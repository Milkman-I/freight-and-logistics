import { ADDRESS_REQUIRED_MSG, extractIbanSwiftDepositFields, normalizeIban } from '../helpers'
import type { BankRailDefinition } from '../types'

/**
 * Compliance notes:
 * - Requires aed_bank_v1 endorsement.
 * - UAE-resident individuals & UAE mainland companies are ineligible.
 * - UAE free-zone entities (FZE, FZCO, FZ LLC, DIFC, ADGM) require LICENSE + aeBusinessTradeLicenseV1.
 * - Virtual accounts provision asynchronously.
 */
export const bankMenaRail: BankRailDefinition = {
  schema: 'bank_mena',
  currencies: ['AED'],
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: true,
  knownEndorsements: ['aed_bank_v1'],
  display: {
    symbol: 'د.إ',
    shortTitle: 'UAE Account',
    title: 'UAE Account (AED)',
    railLabel: 'UAE Local',
    subtitle: 'Local AED bank rail · settles to your wallet',
    rails: ['UAE Local'],
  },
  recipientFields: [{ key: 'iban', placeholder: 'IBAN (e.g. AE07...)' }],
  validateRecipient: (input) => {
    if (!input.addressComplete) return ADDRESS_REQUIRED_MSG
    return input.iban.trim() ? null : 'Enter a valid IBAN.'
  },
  buildRecipientDetails: (input) => ({
    schema: 'bank_mena',
    ...input.ownerFields,
    IBAN: normalizeIban(input.iban),
    beneficiaryAddress: input.addressPayload,
  }),
  extractDepositFields: (acc) => extractIbanSwiftDepositFields(acc),
}
