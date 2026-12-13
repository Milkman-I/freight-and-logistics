import { defaultExtractDepositFields, readDetailString } from './helpers'
import type { BankRailDefinition } from './types'

export const bankUkRail: BankRailDefinition = {
  schema: 'bank_uk',
  aliases: [],
  currencies: ['GBP'],
  asyncProvisioning: false,
  firstPartyOnly: true,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: ['gbp_bank_v1'],
  complianceNotes: [
    'Requires gbp_bank_v1 endorsement (34-country allowlist).',
    'First-party pay-ins only (sender name must match account holder).',
  ],
  display: {
    symbol: '£',
    shortTitle: 'UK Account',
    title: 'UK Account (GBP)',
    railLabel: 'Faster Payments',
    subtitle: 'Faster Payments · settles to Base USDC',
    rails: ['Faster Payments'],
  },
  recipientFields: [
    { key: 'routing', placeholder: 'Sort code (6 digits)' },
    { key: 'account', placeholder: 'Account number' },
  ],
  validateRecipient: (input) =>
    input.account.trim() && input.routing.trim()
      ? null
      : 'Enter sort code and account number for UK Faster Payments.',
  buildRecipientDetails: (input) => ({
    schema: 'bank_uk',
    ...input.ownerFields,
    sortCode: input.routing.trim(),
    accountNumber: input.account.trim(),
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const sortCode = acc.routing_number || readDetailString(details, 'sortCode')
    const account = acc.account_number || readDetailString(details, 'accountNumber')
    if (!sortCode && !account) return defaultExtractDepositFields(acc)
    return [
      ...(sortCode ? [{ key: 'sortCode', label: 'Sort Code', value: sortCode, mask: true }] : []),
      ...(account ? [{ key: 'account', label: 'Account', value: account, mask: true }] : []),
    ]
  },
}
