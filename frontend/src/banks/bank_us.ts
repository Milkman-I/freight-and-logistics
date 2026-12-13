import { ADDRESS_REQUIRED_MSG, readDetailString } from './helpers'
import type { BankRailDefinition, DepositField } from './types'

export const bankUsRail: BankRailDefinition = {
  schema: 'bank_us',
  aliases: [],
  currencies: ['USD'],
  asyncProvisioning: true,
  firstPartyOnly: false,
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: true,
  knownEndorsements: ['usd_pr_bank_v1'],
  complianceNotes: [
    'Requires usd_pr_bank_v1 endorsement (up to 5,000,000 USD).',
    'Virtual accounts provision asynchronously and may start pending.',
    'Unavailable to accounts in Pakistan (PK).',
  ],
  display: {
    symbol: '$',
    shortTitle: 'US Checking',
    title: 'US Checking (USD)',
    railLabel: 'ACH · Wire',
    subtitle: 'ACH & Wire · settles to Base USDC',
    rails: ['ACH', 'Wire'],
  },
  recipientFields: [
    { key: 'routing', placeholder: 'Routing number (9 digits)' },
    { key: 'account', placeholder: 'Account number' },
  ],
  validateRecipient: (input) => {
    if (!input.addressComplete) return ADDRESS_REQUIRED_MSG
    if (!input.routing.trim() || !input.account.trim()) {
      return 'Enter routing and account number for US ACH.'
    }
    return null
  },
  buildRecipientDetails: (input) => ({
    schema: 'bank_us',
    ...input.ownerFields,
    routingNumber: input.routing.trim(),
    accountNumber: input.account.trim(),
    beneficiaryAddress: input.addressPayload,
  }),
  extractDepositFields: (acc) => {
    const details = acc.details as Record<string, unknown> | null
    const fields: DepositField[] = []
    const routingAch = readDetailString(details, 'routingNumberACH')
    const routingWire = readDetailString(details, 'routingNumberWire')
    const routingRtp = readDetailString(details, 'routingNumberRTP')
    const hasDedicated = Boolean(routingAch || routingWire || routingRtp)

    if (!hasDedicated && acc.routing_number) {
      fields.push({ key: 'routing', label: 'Routing', value: acc.routing_number, mask: true })
    }
    if (routingAch) {
      fields.push({ key: 'routingAch', label: 'ACH Routing', value: routingAch, mask: true })
    }
    if (routingWire) {
      fields.push({
        key: 'routingWire',
        label: routingAch && routingWire === routingAch ? 'Wire · ABA Routing' : 'Wire Routing',
        value: routingWire,
        mask: true,
      })
    }
    if (routingRtp) {
      fields.push({ key: 'routingRtp', label: 'RTP Routing', value: routingRtp, mask: true })
    }
    if (acc.account_number) {
      fields.push({ key: 'account', label: 'Account', value: acc.account_number, mask: true })
    }
    return fields
  },
}
