import { defaultExtractDepositFields } from './helpers'
import type { BankRailDefinition } from './types'

export const bankCoBrebRail: BankRailDefinition = {
  schema: 'bank_co_breb',
  aliases: [],
  currencies: ['COP'],
  asyncProvisioning: true,
  firstPartyOnly: false,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: [],
  complianceNotes: [
    'Virtual accounts provision asynchronously; check GET /v1/channels for COP availability.',
  ],
  display: {
    symbol: 'COL$',
    shortTitle: 'Colombia',
    title: 'Colombia Account (COP)',
    railLabel: 'Bre-B',
    subtitle: 'Bre-B local rail · settles to Base USDC',
    rails: ['Bre-B'],
  },
  recipientFields: [{ key: 'account', placeholder: 'Bre-B key' }],
  validateRecipient: (input) => (input.account.trim() ? null : 'Enter the recipient Bre-B key.'),
  buildRecipientDetails: (input) => ({
    schema: 'bank_co_breb',
    name: input.displayName,
    key: input.account.trim(),
  }),
  extractDepositFields: defaultExtractDepositFields,
}
