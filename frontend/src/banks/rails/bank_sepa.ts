import { extractIbanSwiftDepositFields, normalizeIban } from '../helpers'
import type { BankRailDefinition } from '../types'

/**
 * Compliance notes:
 * - Optional eur_va_named_v1 endorsement unlocks named EUR IBANs (otherwise Due-named).
 * - Supports 1st-party and 3rd-party SEPA & SEPA Instant pay-ins.
 */
export const bankSepaRail: BankRailDefinition = {
  schema: 'bank_sepa',
  currencies: ['EUR'],
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: ['eur_va_named_v1'],
  display: {
    symbol: '€',
    shortTitle: 'European IBAN',
    title: 'European IBAN (EUR)',
    railLabel: 'SEPA Instant',
    subtitle: 'SEPA & SEPA Instant · settles to your wallet',
    rails: ['SEPA'],
  },
  recipientFields: [{ key: 'iban', placeholder: 'IBAN (e.g. DE89370400440532013000)' }],
  validateRecipient: (input) => (input.iban.trim() ? null : 'Enter a valid IBAN.'),
  buildRecipientDetails: (input) => ({
    schema: 'bank_sepa',
    ...input.ownerFields,
    IBAN: normalizeIban(input.iban),
  }),
  extractDepositFields: (acc) => extractIbanSwiftDepositFields(acc),
}
