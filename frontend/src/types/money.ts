/* ============================================================
   F&L types — money & onboarding (src/types/money.ts)
   Mirrors FastAPI responses.
   ============================================================ */

import type { AccountType, KycStatus, TosStatus } from './user'

export type ChannelType = 'deposit' | 'static_deposit' | 'withdrawal'

export type MetaCategory = {
  code: string
  name: string
  accountType?: AccountType
  active?: boolean
}

export type MetaCountry = {
  code: string
  name: string
  currency?: string
  schemas?: string[]
  isSupported?: boolean
}

export type OnboardingStatus = {
  due_account_id: string | null
  account_type: AccountType | null
  country: string | null
  category: string | null
  kyc_status: KycStatus
  tos_status: TosStatus
  tos_url: string | null
  open_tasks_count: number
}

export type OnboardingAccountResponse = {
  due_account_id: string
  kyc_status: KycStatus
  tos_status: TosStatus
  tos_url: string | null
  kyc_url: string | null
}

export type ComplianceTask = {
  submission_id: string | null
  information_request_id: string | null
  kind: string
  preset_code: string | null
  subject_kind: string | null
  is_video_id: boolean
  attempt_number: number
  status: string
}

export type EndorsementSummary = {
  code: string
  status: string
}

export type ComplianceTasksResponse = {
  tasks: ComplianceTask[]
  endorsements: EndorsementSummary[]
}

export type EndorsementRequestResponse = {
  code: string
  status: string
  open_submission_id: string | null
}

export type HostedLinkResponse = {
  url: string
  kind: 'hosted_submission' | 'sumsub_video_id' | 'rfi_session'
}

export type WalletRow = {
  id: string
  user_id: string
  kind: 'external'
  due_wallet_id: string | null
  address: string
  network_family: 'evm' | 'starknet'
  is_primary: boolean
  created_at: string
  updated_at?: string
}

export type AvailableBankChannel = {
  schema_in: string
  currency_in: string
  currency_out: string
  rail: string
  endorsements_required: string[]
}

export type VirtualAccountRow = {
  id: string
  user_id: string
  wallet_id: string | null
  due_va_id: string | null
  due_va_key: string
  schema_in: string
  currency_in: string
  rail_out: string
  currency_out: string
  reference: string | null
  routing_number: string | null
  account_number: string | null
  iban: string | null
  bank_name: string | null
  beneficiary_name: string | null
  details?: Record<string, unknown> | null
  is_named: boolean
  status: 'pending' | 'active' | 'failed' | 'deactivated'
  created_at: string
}

export type RecipientRow = {
  id: string
  user_id: string
  due_recipient_id: string
  label: string
  schema: string
  is_external: boolean
  is_active: boolean
  details: Record<string, unknown>
  created_at: string
}

export type TransferRow = {
  id: string
  user_id: string
  wallet_id: string | null
  recipient_id: string | null
  due_transfer_id: string
  external_id: string | null
  direction: 'in' | 'out'
  amount: number | string
  currency: string
  source_currency: string | null
  destination_currency: string | null
  rail: string | null
  status: string
  fx_rate: string | number | null
  fee: number | string
  app_fee: number | string
  usd_equivalent: number | string | null
  description: string
  counterparty: string
  category: string
  expires_at?: string | null
  created_at: string
}

export type TransferInformationRequest = {
  id: string | null
  kind: string
  status: string
  reason: string | null
  preset_code: string | null
  submission_id: string | null
  submission_status: string | null
  created_at: string | null
}

export type TransferQuoteRequest = {
  source: {
    rail: string
    currency: string
    amount?: string | null
    channel_type?: ChannelType | null
  }
  destination: {
    rail: string
    currency: string
    amount?: string | null
    channel_type?: ChannelType | null
  }
}

export type CreateTransferResponse = {
  transfer: TransferRow
  execution_mode: 'funding_address' | 'fiat_instructions' | 'idempotent_replay'
  funding_address?: { address?: string; details?: Record<string, unknown> } | null
  transfer_instructions?: Record<string, unknown> | null
}

export type FxMarket = {
  pair: string
  rate: number
  markupBps: number
  updatedAt: string
}

export type FxQuote = {
  currencyIn: string
  currencyOut: string
  amountIn: string
  amountOut: string
  rate: number
  markupBps: number
  createdAt: string
}

export type RuntimeConfig = {
  default_settlement_rail: string
  default_settlement_currency: string
  default_payout_rail: string
  default_payout_currency: string
  is_sandbox: boolean
  enable_sandbox_tools: boolean
}

export type QuoteRailCandidate = {
  rail: string
  railDisplayName: string
  channelType: 'deposit' | 'static_deposit' | 'withdrawal'
  feeBps: number
  feeFixed: number
  speed: string
  speedRank: number
  schemas?: string[]
  purposeCodes?: string[]
}

export type QuoteCurrencyOption = {
  currency: string
  channels: QuoteRailCandidate[]
}

export type QuoteRailOption = {
  id: string
  rail: string
  currency: string
  label: string
  schemas?: string[]
  purposeCodes?: string[]
}
