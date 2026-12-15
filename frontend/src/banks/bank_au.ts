import { ADDRESS_REQUIRED_MSG, defaultExtractDepositFields, readDetailString } from './helpers'
import type { BankRailDefinition } from './types'

export const bankAuRail: BankRailDefinition = {
  schema: 'bank_au',
  aliases: [],
  currencies: ['AUD'],
  asyncProvisioning: false,
  firstPartyOnly: true,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: true,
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
    { key: 'routing', placeholder: 'BSB code (6 digits)' },
    { key: 'account', placeholder: 'Account number' },
  ],
  validateRecipient: (input) => {
    if (!input.addressComplete) return ADDRESS_REQUIRED_MSG
    if (!input.account.trim() || !input.routing.trim()) {
      return 'Enter BSB code and account number for Australian NPP.'
    }
    return null
  },
  buildRecipientDetails: (input) => ({
    schema: 'bank_au',
    ...input.ownerFields,
    bsbCode: input.routing.trim().replace(/[-\s]+/g, ''),
    accountNumber: input.account.trim(),
    beneficiaryAddress: input.addressPayload,
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const bsb =
      acc.routing_number || readDetailString(details, 'bsbCode') || readDetailString(details, 'bsb')
    const account = acc.account_number || readDetailString(details, 'accountNumber')
    if (!bsb && !account) return defaultExtractDepositFields(acc)
    return [
      ...(bsb ? [{ key: 'bsb', label: 'BSB', value: bsb, mask: true }] : []),
      ...(account ? [{ key: 'account', label: 'Account', value: account, mask: true }] : []),
    ]
  },
}
