import { defaultExtractDepositFields } from './helpers'
import type { BankRailDefinition } from './types'

export const bankAfricaRail: BankRailDefinition = {
  schema: 'bank_africa',
  aliases: ['bank_ng'],
  currencies: ['NGN'],
  asyncProvisioning: false,
  firstPartyOnly: false,
  requiresInstitutionLookup: true,
  defaultInstitutionCountry: 'NG',
  institutionCountryOptions: [
    { value: 'NG', label: 'Nigeria (NG)' },
    { value: 'KE', label: 'Kenya (KE)' },
    { value: 'GH', label: 'Ghana (GH)' },
    { value: 'ZA', label: 'South Africa (ZA)' },
    { value: 'UG', label: 'Uganda (UG)' },
    { value: 'TZ', label: 'Tanzania (TZ)' },
    { value: 'SN', label: 'Senegal (SN)' },
    { value: 'CM', label: 'Cameroon (CM)' },
  ],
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
    { key: 'routing', placeholder: 'Bank / Institution ID' },
  ],
  validateRecipient: (input) => {
    if (!input.routing.trim()) return 'Select or enter a bank / financial institution.'
    if (!input.account.trim()) return 'Enter the recipient account number.'
    return null
  },
  buildRecipientDetails: (input) => ({
    schema: input.schema,
    financialInstitutionId: input.routing.trim(),
    accountNumber: input.account.trim(),
    accountName: input.displayName,
  }),
  extractDepositFields: defaultExtractDepositFields,
}
