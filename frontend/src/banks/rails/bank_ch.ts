import { extractIbanSwiftDepositFields, normalizeIban } from '../helpers'
import type { BankRailDefinition } from '../types'

/**
 * Compliance notes:
 * - Requires chf_bank_v1 endorsement.
 * - First-party pay-ins only (Due-named virtual accounts).
 */
export const bankChRail: BankRailDefinition = {
  schema: 'bank_ch',
  currencies: ['CHF'],
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: ['chf_bank_v1'],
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
    IBAN: normalizeIban(input.iban),
  }),
  extractDepositFields: (acc) => extractIbanSwiftDepositFields(acc),
}
