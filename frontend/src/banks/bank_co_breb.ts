import { defaultExtractDepositFields } from './helpers'
import type { BankRailDefinition } from './types'

export const bankCoBrebRail: BankRailDefinition = {
  schema: 'bank_co_breb',
  aliases: [],
  currencies: ['COP'],
  asyncProvisioning: true,
  firstPartyOnly: false,
  requiresInstitutionLookup: true,
  defaultInstitutionCountry: 'CO',
  institutionCountryOptions: [{ value: 'CO', label: 'Colombia (CO)' }],
  needsBeneficiaryAddress: false,
  knownEndorsements: [],
  complianceNotes: [
    'Virtual accounts provision asynchronously; check GET /v1/channels for COP availability.',
    'Institution IDs can be discovered via /api/meta/institutions/CO/bank_co_breb.',
  ],
  display: {
    symbol: 'COL$',
    shortTitle: 'Colombia',
    title: 'Colombia Account (COP)',
    railLabel: 'Bre-B',
    subtitle: 'Bre-B local rail · settles to Base USDC',
    rails: ['Bre-B'],
  },
  recipientFields: [
    { key: 'account', placeholder: 'Account number / Bre-B key' },
    { key: 'routing', placeholder: 'Bank / Institution code (optional)' },
  ],
  validateRecipient: (input) =>
    input.account.trim() ? null : 'Enter the recipient account number or Bre-B key.',
  buildRecipientDetails: (input) => ({
    schema: 'bank_co_breb',
    ...input.ownerFields,
    accountNumber: input.account.trim(),
    ...(input.routing.trim() ? { bankCode: input.routing.trim() } : {}),
  }),
  extractDepositFields: defaultExtractDepositFields,
}
