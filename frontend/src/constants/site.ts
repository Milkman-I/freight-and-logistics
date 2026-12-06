/* ============================================================
   F&L constants — site content (src/constants/site.ts)
   All marketing copy lives here so pages stay lean.
   ============================================================ */

import type { ICONS } from '../components/iconPaths'

type IconKey = keyof typeof ICONS

export const NAV_LINKS = [
  { label: 'Products', to: '#products' },
  { label: 'Use Cases', to: '#use-cases' },
  { label: 'Rails', to: '#rails' },
  { label: 'Security', to: '#security' },
] as const

export const RAIL_PILLS: readonly { label: string; flag?: string; icon?: IconKey }[] = [
  { label: 'US ACH', flag: '/flags/us.svg' },
  { label: 'Fedwire', icon: 'bank' },
  { label: 'SEPA Instant', flag: '/flags/eu.svg' },
  { label: 'Named EUR IBAN', flag: '/flags/eu.svg' },
  { label: 'Base USDC', icon: 'wallet' },
  { label: 'Base EURC', icon: 'wallet' },
  { label: 'Due MPC Vault', icon: 'vault' },
  { label: 'Sumsub KYC / KYB', icon: 'userCheck' },
  { label: '0x & Starknet', icon: 'layers' },
  { label: 'Signed Webhooks', icon: 'shieldCheck' },
]

export const PRODUCT_STAGES = [
  {
    id: 'collect',
    word: 'COLLECT',
    title: 'Collect in USD & EUR with named account details',
    body: 'Issue dedicated US ACH & Fedwire routing numbers and named European SEPA IBANs verified to your legal entity. Every inbound fiat transfer settles automatically into Base.',
    ctaLabel: 'Open collection accounts',
  },
  {
    id: 'hold',
    word: 'HOLD',
    title: 'Hold balances in an MPC Vault or self-custody wallet',
    body: 'Auto-provision a server-secured Due MPC Vault for 1-click treasury operations or connect your own EVM / Starknet address — you remain in direct control.',
    ctaLabel: 'Explore wallet custody',
  },
  {
    id: 'convert',
    word: 'CONVERT',
    title: 'Convert fiat and Base stablecoins at transparent quotes',
    body: 'Lock live FX rates between USD, EUR, USDC, and EURC before executing with 0% F&L platform markup and upfront fee clarity.',
    ctaLabel: 'Preview live FX',
  },
  {
    id: 'payout',
    word: 'PAY OUT',
    title: 'Pay out globally to bank accounts and wallets',
    body: 'Send vendor, carrier, and payroll payouts from one multi-recipient book with per-transaction caps, 24h limits, and idempotent settlement tracking.',
    ctaLabel: 'Start sending payouts',
  },
] as const

export const COST_LESS_ITEMS = [
  {
    num: '01',
    title: 'No pre-funding trapped capital',
    body: 'Fund transfers when you execute them in USD, EUR, or Base stablecoins rather than parking idle cash across regional correspondent banks.',
  },
  {
    num: '02',
    title: 'Every fee on the quote before you confirm',
    body: 'Spot rate, rail fee, and settlement output are locked upfront for every FX quote — with 0% F&L platform markup.',
  },
  {
    num: '03',
    title: 'Dual custody flexibility',
    body: 'Run automated 1-click payouts via Due MPC Vaults or settle incoming deposits directly to your own 0x or Starknet wallet.',
  },
  {
    num: '04',
    title: 'Live rail & settlement visibility',
    body: 'Track every ACH, Wire, SEPA Instant, and Base leg in real time with status webhooks and audit-ready transaction receipts.',
  },
  {
    num: '05',
    title: 'Individual KYC & Business KYB',
    body: 'Automated Sumsub identity or corporate verification opens both US checking and European IBAN capabilities inside one workflow.',
  },
  {
    num: '06',
    title: 'One platform instead of five',
    body: 'Onboarding, virtual accounts, FX quoting, recipient books, and custody rails unified inside one workspace and REST API.',
  },
] as const

export const TICKER_METRICS = [
  { value: '2 min', label: 'to open an account' },
  { value: '<60s', label: 'identity check' },
  { value: '0%', label: 'F&L FX markup' },
  { value: '24/7', label: 'Base settlement' },
  { value: 'USD & EUR', label: 'named accounts' },
  { value: '100%', label: 'idempotent ledger' },
] as const

export const USE_CASE_CARDS: readonly {
  title: string
  body: string
  tags: string
  icon: IconKey
}[] = [
  {
    title: 'Freight & Logistics',
    body: 'Collect shipper invoices on local US & EU bank rails and settle carriers or customs brokers on time without wire delays.',
    tags: 'Virtual Accounts · Payouts · FX',
    icon: 'truck',
  },
  {
    title: 'Global Freelancers',
    body: 'Give US and European clients local bank details in your own legal name and receive Base USDC/EURC in seconds.',
    tags: 'Named IBAN · US Checking · MPC Vault',
    icon: 'user',
  },
  {
    title: 'Cross-Border Treasury',
    body: 'Consolidate USD ACH and SEPA receivables into one Base settlement balance with configurable transfer caps.',
    tags: 'Multi-Rail · Vault Controls · Ledger',
    icon: 'vault',
  },
  {
    title: 'Remote Payroll',
    body: 'Maintain a vetted recipient address book and disburse supplier or contractor batches with signed webhook receipts.',
    tags: 'Recipients · Payouts · Webhooks',
    icon: 'send',
  },
  {
    title: 'Web3 & On-Chain Teams',
    body: 'Bridge traditional client retainers on ACH/SEPA straight into self-custody 0x or Starknet treasury wallets.',
    tags: '0x Wallets · Base · FX Quotes',
    icon: 'wallet',
  },
  {
    title: 'B2B Suppliers',
    body: 'Accept domestic transfers from buyers in North America and Europe while eliminating correspondent FX leakage.',
    tags: 'Collections · KYB · Zero Markup',
    icon: 'building',
  },
]

export const ACCOUNT_TIERS = {
  individual: {
    wordmark: 'PERSONAL',
    badge: 'Individual KYC',
    title: 'Global accounts for individuals',
    subtitle: 'Freelancers, remote operators, and solo earners collecting USD & EUR.',
    bullets: [
      'Sub-minute Sumsub individual KYC verification',
      'US checking (ACH & Wire) + Named EUR SEPA IBAN',
      '1-click Due MPC Vault or bring your own 0x / Starknet wallet',
      'Transparent live FX quotes with 0% F&L platform markup',
    ],
    cta: 'Open personal account',
  },
  business: {
    wordmark: 'BUSINESS',
    badge: 'Corporate KYB',
    title: 'Treasury rails for companies',
    subtitle: 'Freight forwarders, logistics operators, and B2B cross-border teams.',
    bullets: [
      'Hosted corporate KYB onboarding & RFI submission center',
      'Named USD & EUR collection accounts settled into Base USDC / EURC',
      'Multi-recipient vendor payout book with per-tx & 24h cap controls',
      'Signed webhook audit log & idempotent REST API transfers',
    ],
    cta: 'Open business account',
  },
} as const

export const LIVE_STEPS = [
  {
    step: '01',
    title: 'Create your account',
    body: 'Sign up with email in seconds and pick Individual or Freight & Business treasury mode.',
    badge: 'POST /signup',
    line1: '201 account_created',
    toastTitle: 'Workspace initialized',
    toastSub: 'profile.status -> pending_kyc',
  },
  {
    step: '02',
    title: 'Verify KYC or KYB',
    body: 'Complete one automated Sumsub identity or business check and accept ToS inline.',
    badge: 'Sumsub Check',
    line1: '200 endorsement.approved',
    toastTitle: 'Compliance cleared',
    toastSub: 'rails.usd_eur -> enabled',
  },
  {
    step: '03',
    title: 'Open USD & EUR accounts',
    body: 'Generate your US ACH/Wire routing number and named European SEPA IBAN in one click.',
    badge: 'POST /api/virtual-accounts',
    line1: '201 DE89 •••• 0130',
    toastTitle: 'Virtual accounts active',
    toastSub: 'settlement -> Base USDC / EURC',
  },
  {
    step: '04',
    title: 'Collect & pay out',
    body: 'Receive domestic wires, convert with 0% F&L markup, and settle vendors worldwide.',
    badge: 'POST /api/transfers',
    line1: '200 transfer.settled',
    toastTitle: 'Webhook synced',
    toastSub: 'ledger -> reconciled',
  },
] as const
