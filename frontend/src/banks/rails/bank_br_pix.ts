import { readDetailString } from '../helpers'
import type { BankRailDefinition } from '../types'

/**
 * Compliance notes:
 * - Requires brl_bank_v1 endorsement (limit 1,200,000 BRL).
 * - Brazil residents require CPF (named VAs, 1st-party only); non-BR residents get Due-named details (1st/3rd party).
 * - Businesses require INCORPORATION_CERT, TAX_ID_NUMBER (CNPJ/NIPC), kybQuestionnaireBrV1, and UBO checks.
 */
export const bankBrPixRail: BankRailDefinition = {
  schema: 'bank_br_pix',
  currencies: ['BRL'],
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: false,
  knownEndorsements: ['brl_bank_v1'],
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
    schema: 'bank_br_pix',
    pixKey: input.account.trim(),
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const pixKey = acc.account_number || readDetailString(details, 'pixKey')
    return pixKey ? [{ key: 'pixKey', label: 'PIX Key', value: pixKey, mask: true }] : []
  },
}
