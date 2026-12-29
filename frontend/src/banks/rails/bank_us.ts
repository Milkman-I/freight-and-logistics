import { ADDRESS_REQUIRED_MSG, readDetailString } from '../helpers'
import type { BankRailDefinition, DepositField } from '../types'

/**
 * Compliance notes:
 * - Requires usd_pr_bank_v1 endorsement (up to 5,000,000 USD).
 * - Virtual accounts provision asynchronously and may start pending.
 * - Unavailable to accounts in Pakistan (PK).
 */
export const bankUsRail: BankRailDefinition = {
  schema: 'bank_us',
  currencies: ['USD'],
  requiresInstitutionLookup: false,
  needsBeneficiaryAddress: true,
  knownEndorsements: ['usd_pr_bank_v1'],
  display: {
    symbol: '$',
    shortTitle: 'US Checking',
    title: 'US Checking (USD)',
    railLabel: 'ACH · Wire',
    subtitle: 'ACH & Wire · settles to your wallet',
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
    const details = acc.details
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
    const accountNumber = acc.account_number || readDetailString(details, 'accountNumber')
    if (accountNumber) {
      fields.push({ key: 'account', label: 'Account', value: accountNumber, mask: true })
    }
    return fields
  },
}
