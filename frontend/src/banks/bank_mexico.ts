import { readDetailString } from './helpers'
import type { BankRailDefinition } from './types'

export const bankMexicoRail: BankRailDefinition = {
  schema: 'bank_mexico',
  aliases: [],
  currencies: ['MXN'],
  asyncProvisioning: false,
  firstPartyOnly: false,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: [],
  complianceNotes: [
    'No additional endorsement required beyond base KYC.',
    'Supports 1st-party and 3rd-party SPEI CLABE transfers.',
  ],
  display: {
    symbol: 'MX$',
    shortTitle: 'Mexico',
    title: 'Mexico Account (MXN)',
    railLabel: 'SPEI',
    subtitle: 'SPEI CLABE · settles to Base USDC',
    rails: ['SPEI'],
  },
  recipientFields: [{ key: 'account', placeholder: 'SPEI CLABE (18 digits)' }],
  validateRecipient: (input) => (input.account.trim() ? null : 'Enter a valid SPEI CLABE.'),
  buildRecipientDetails: (input) => ({
    schema: 'bank_mexico',
    clabe: input.account.trim(),
    beneficiaryName: input.displayName,
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const clabe = acc.account_number || readDetailString(details, 'clabe')
    return clabe ? [{ key: 'clabe', label: 'SPEI CLABE', value: clabe, mask: true }] : []
  },
}
