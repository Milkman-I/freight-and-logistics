import { readDetailString } from './helpers'
import type { BankRailDefinition } from './types'

export const bankBrPixRail: BankRailDefinition = {
  schema: 'bank_br_pix',
  aliases: ['bank_brazil'],
  currencies: ['BRL'],
  asyncProvisioning: false,
  firstPartyOnly: false,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: ['brl_bank_v1'],
  complianceNotes: [
    'Requires brl_bank_v1 endorsement (limit 1,200,000 BRL).',
    'Brazil residents require CPF (named VAs, 1st-party only); non-BR residents get Due-named details (1st/3rd party).',
    'Businesses require INCORPORATION_CERT, TAX_ID_NUMBER (CNPJ/NIPC), kybQuestionnaireBrV1, and UBO checks.',
  ],
  display: {
    symbol: 'R$',
    shortTitle: 'Brazil PIX',
    title: 'Brazil PIX (BRL)',
    railLabel: 'PIX',
    subtitle: 'Instant PIX key · settles to Base USDC',
    rails: ['PIX'],
  },
  recipientFields: [{ key: 'account', placeholder: 'PIX Key (CPF / email / EVP)' }],
  validateRecipient: (input) => (input.account.trim() ? null : 'Enter a valid PIX key.'),
  buildRecipientDetails: (input) => ({
    schema: input.schema,
    ...input.ownerFields,
    pixKey: input.account.trim(),
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const pixKey = acc.account_number || readDetailString(details, 'pixKey')
    return pixKey ? [{ key: 'pixKey', label: 'PIX Key', value: pixKey, mask: true }] : []
  },
}
