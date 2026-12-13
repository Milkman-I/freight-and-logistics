import { defaultExtractDepositFields, readDetailString } from './helpers'
import type { BankRailDefinition } from './types'

export const bankAuRail: BankRailDefinition = {
  schema: 'bank_au',
  aliases: [],
  currencies: ['AUD'],
  asyncProvisioning: false,
  firstPartyOnly: true,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: ['aud_bank_v1'],
  complianceNotes: [
    'Requires aud_bank_v1 endorsement (34-country allowlist).',
    'First-party pay-ins only (Due-named virtual accounts).',
  ],
  display: {
    symbol: 'A$',
    shortTitle: 'Australia',
    title: 'Australian Account (AUD)',
    railLabel: 'BSB · NPP',
    subtitle: 'BSB & NPP · settles to Base USDC',
    rails: ['AUD Local'],
  },
  recipientFields: [
    { key: 'routing', placeholder: 'BSB (6 digits)' },
    { key: 'account', placeholder: 'Account number' },
  ],
  validateRecipient: (input) =>
    input.account.trim() && input.routing.trim()
      ? null
      : 'Enter BSB and account number for Australian NPP.',
  buildRecipientDetails: (input) => ({
    schema: 'bank_au',
    ...input.ownerFields,
    bsb: input.routing.trim(),
    accountNumber: input.account.trim(),
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const bsb = acc.routing_number || readDetailString(details, 'bsb')
    const account = acc.account_number || readDetailString(details, 'accountNumber')
    if (!bsb && !account) return defaultExtractDepositFields(acc)
    return [
      ...(bsb ? [{ key: 'bsb', label: 'BSB', value: bsb, mask: true }] : []),
      ...(account ? [{ key: 'account', label: 'Account', value: account, mask: true }] : []),
    ]
  },
}
