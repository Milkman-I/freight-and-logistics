import { defaultExtractDepositFields } from './helpers'
import type { BankRailDefinition } from './types'

export const bankAfricaRail: BankRailDefinition = {
  schema: 'bank_africa',
  aliases: ['bank_ng'],
  currencies: ['NGN'],
  asyncProvisioning: false,
  firstPartyOnly: false,
  requiresInstitutionLookup: true,
  needsBeneficiaryAddress: false,
  knownEndorsements: [],
  complianceNotes: [
    'No additional endorsement required beyond base KYC.',
    'Requires bank/institution lookup via /api/meta/institutions/{country}/bank_africa.',
  ],
  display: {
    symbol: '₦',
    shortTitle: 'Nigeria',
    title: 'Nigeria Account (NGN)',
    railLabel: 'NGN Local',
    subtitle: 'Local NGN rail · settles to Base USDC',
    rails: ['NGN Local'],
  },
  recipientFields: [
    { key: 'account', placeholder: 'Account number' },
    { key: 'routing', placeholder: 'Bank / Institution code (optional)' },
  ],
  validateRecipient: (input) =>
    input.account.trim() ? null : 'Enter the recipient account number.',
  buildRecipientDetails: (input) => ({
    schema: input.schema,
    ...input.ownerFields,
    accountNumber: input.account.trim(),
    ...(input.routing.trim() ? { bankCode: input.routing.trim() } : {}),
  }),
  extractDepositFields: defaultExtractDepositFields,
}
