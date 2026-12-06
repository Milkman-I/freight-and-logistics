/* ============================================================
   F&L services — FastAPI Backend Client (src/services/api.ts)
   Typed wrapper around all backend endpoints, attaching Supabase JWT.
   ============================================================ */

import { supabase } from './supabase'
import type {
  AvailableBankChannel,
  ComplianceTasksResponse,
  CreateTransferResponse,
  EndorsementRequestResponse,
  FxMarket,
  FxQuote,
  HostedLinkResponse,
  MetaCategory,
  MetaCountry,
  OnboardingAccountResponse,
  OnboardingStatus,
  RecipientRow,
  TransferEstimateOrQuoteRequest,
  TransferRow,
  VirtualAccountRow,
  WalletRow,
} from '../types/money'
import type { AccountType } from '../types/user'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(
  /\/+$/,
  '',
)

export class ApiError extends Error {
  status: number
  code: string
  fields: Record<string, unknown> | null

  constructor(
    status: number,
    code: string,
    message: string,
    fields: Record<string, unknown> | null = null,
  ) {
    super(message)
    this.status = status
    this.code = code
    this.fields = fields
  }
}

async function apiRequest<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST' | 'DELETE'
    body?: unknown
    auth?: boolean
  } = {},
): Promise<T> {
  const { method = 'GET', body, auth = true } = options
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  if (auth) {
    const { data } = await supabase.auth.getSession()
    const token = data.session?.access_token
    if (!token) {
      throw new ApiError(401, 'missing_bearer_token', 'Please sign in to continue.')
    }
    headers.Authorization = `Bearer ${token}`
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  const rawText = await res.text()
  let parsed: unknown = null
  if (rawText) {
    try {
      parsed = JSON.parse(rawText)
    } catch {
      parsed = { message: rawText }
    }
  }

  if (!res.ok) {
    const obj = (parsed && typeof parsed === 'object' ? parsed : {}) as Record<string, unknown>
    const detail = obj.detail
    if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
      const d = detail as Record<string, unknown>
      const fields = (d.fields as Record<string, unknown> | null) ?? null
      const baseMsg = String(d.message || `Request failed (${res.status})`)
      const fieldList = fields
        ? Object.entries(fields)
            .map(([k, v]) => `${k} (${String(v)})`)
            .join(', ')
        : ''
      throw new ApiError(
        res.status,
        String(d.code || 'api_error'),
        fieldList ? `${baseMsg}: ${fieldList}` : baseMsg,
        fields,
      )
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as Record<string, unknown>
      throw new ApiError(
        res.status,
        'validation_error',
        String(first.msg || 'Invalid request input.'),
      )
    }
    throw new ApiError(
      res.status,
      'api_error',
      String(obj.message || rawText || `Request failed (${res.status})`),
    )
  }

  return parsed as T
}

function formatCodeLabel(code: string): string {
  return code.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

function extractList(raw: unknown, ...keys: string[]): unknown[] {
  if (Array.isArray(raw)) return raw
  if (raw && typeof raw === 'object') {
    const obj = raw as Record<string, unknown>
    for (const k of keys) {
      if (Array.isArray(obj[k])) return obj[k] as unknown[]
    }
  }
  return []
}

// ---------- Meta ----------

export async function getCategories(accountType: AccountType): Promise<MetaCategory[]> {
  const raw = await apiRequest<unknown>(
    `/api/meta/categories?account_type=${encodeURIComponent(accountType)}`,
    { auth: false },
  )
  return extractList(raw, 'items')
    .map((entry) => {
      const o = entry as Record<string, unknown>
      const code = String(o.code || '')
      return {
        code,
        name: String(o.name || formatCodeLabel(code)),
        accountType: o.accountType as AccountType | undefined,
        active: o.active as boolean | undefined,
      }
    })
    .filter((c) => c.code && c.active !== false)
}

export async function getCountries(): Promise<MetaCountry[]> {
  const raw = await apiRequest<unknown>('/api/meta/countries', { auth: false })
  return extractList(raw, 'items')
    .map((entry) => {
      const o = entry as Record<string, unknown>
      const code = String(o.code2 || o.code || '').toUpperCase()
      return {
        code,
        name: String(o.nameIso || o.name || code),
        currency: o.currency ? String(o.currency) : undefined,
        schemas: Array.isArray(o.schemas) ? (o.schemas as string[]) : undefined,
        isSupported: o.isSupported !== false,
      }
    })
    .filter((c) => c.code && c.isSupported !== false)
    .sort((a, b) => a.name.localeCompare(b.name))
}

// ---------- Onboarding ----------

export async function getOnboardingStatus(sync = false): Promise<OnboardingStatus> {
  return apiRequest<OnboardingStatus>(`/api/onboarding/status?sync=${sync}`)
}

export async function createOnboardingAccount(payload: {
  type: AccountType
  name: string
  country: string
  category: string
  kyc_return_url?: string | null
}): Promise<OnboardingAccountResponse> {
  return apiRequest<OnboardingAccountResponse>('/api/onboarding/account', {
    method: 'POST',
    body: payload,
  })
}

export async function getTosLink(
  redirectUrl?: string | null,
): Promise<{ tos_status: string; tos_url: string | null }> {
  return apiRequest('/api/onboarding/tos/link', {
    method: 'POST',
    body: redirectUrl ? { redirect_url: redirectUrl } : {},
  })
}

export async function getKycLink(
  force = false,
): Promise<{ kyc_status: string; kyc_url: string | null }> {
  return apiRequest('/api/onboarding/kyc/link', {
    method: 'POST',
    body: { force },
  })
}

// ---------- Compliance ----------

export async function getComplianceTasks(sync = false): Promise<ComplianceTasksResponse> {
  return apiRequest<ComplianceTasksResponse>(`/api/compliance/tasks?sync=${sync}`)
}

export async function requestEndorsement(code: string): Promise<EndorsementRequestResponse> {
  return apiRequest<EndorsementRequestResponse>(
    `/api/compliance/endorsements/${encodeURIComponent(code)}`,
    { method: 'POST', body: {} },
  )
}

export async function getSubmissionLink(submissionId: string): Promise<HostedLinkResponse> {
  return apiRequest<HostedLinkResponse>(
    `/api/compliance/submissions/${encodeURIComponent(submissionId)}/link`,
    { method: 'POST', body: {} },
  )
}

export async function getRfiLink(rfiId: string): Promise<HostedLinkResponse> {
  return apiRequest<HostedLinkResponse>(`/api/compliance/rfi/${encodeURIComponent(rfiId)}/link`, {
    method: 'POST',
    body: {},
  })
}

// ---------- Wallets ----------

export async function listWallets(): Promise<WalletRow[]> {
  const res = await apiRequest<{ wallets: WalletRow[] }>('/api/wallets')
  return res.wallets ?? []
}

export async function createVaultWallet(): Promise<WalletRow> {
  return apiRequest<WalletRow>('/api/wallets/vault', { method: 'POST', body: {} })
}

export async function linkExternalWallet(payload: {
  address: string
  network_family: 'evm' | 'starknet'
  set_primary?: boolean
}): Promise<WalletRow> {
  return apiRequest<WalletRow>('/api/wallets/external', { method: 'POST', body: payload })
}

export async function getWalletBalance(walletId: string): Promise<unknown> {
  return apiRequest<unknown>(`/api/wallets/${encodeURIComponent(walletId)}/balance`)
}

// ---------- Virtual Accounts ----------

export async function getAvailableBankChannels(): Promise<AvailableBankChannel[]> {
  const res = await apiRequest<unknown>('/api/meta/channels?only_available=true')
  const rawList = extractList(res, 'channels', 'items')

  const priority = ['USD', 'EUR', 'GBP', 'AED', 'AUD', 'MXN', 'BRL', 'COP', 'NGN']
  const byKey = new Map<string, AvailableBankChannel>()

  for (const raw of rawList) {
    if (!raw || typeof raw !== 'object') continue
    const ch = raw as Record<string, unknown>
    if (ch.type !== 'static_deposit') continue

    const currencyIn = String(ch.currencyCode || '').toUpperCase()
    const rail = String(ch.rail || '')
    const rs = (
      ch.railSettings && typeof ch.railSettings === 'object' ? ch.railSettings : {}
    ) as Record<string, unknown>
    const schemas = Array.isArray(rs.schemas) ? (rs.schemas as string[]) : []
    const bankSchemas = schemas.filter((s) => typeof s === 'string' && s.startsWith('bank_'))
    if (!currencyIn || bankSchemas.length === 0) continue

    const endorsements = Array.isArray(ch.endorsementsRequired)
      ? (ch.endorsementsRequired as unknown[]).map((x) => String(x)).filter(Boolean)
      : []

    for (const bankSchema of bankSchemas) {
      const key = `${bankSchema}:${currencyIn}`
      const existing = byKey.get(key)
      if (existing) {
        for (const e of endorsements) {
          if (!existing.endorsements_required.includes(e)) {
            existing.endorsements_required.push(e)
          }
        }
        continue
      }

      byKey.set(key, {
        schema_in: bankSchema,
        currency_in: currencyIn,
        currency_out: currencyIn === 'EUR' ? 'EURC' : 'USDC',
        rail,
        endorsements_required: [...endorsements],
      })
    }
  }

  return Array.from(byKey.values()).sort((a, b) => {
    const ia = priority.indexOf(a.currency_in)
    const ib = priority.indexOf(b.currency_in)
    if (ia !== -1 && ib !== -1) return ia - ib
    if (ia !== -1) return -1
    if (ib !== -1) return 1
    return a.currency_in.localeCompare(b.currency_in)
  })
}

export async function listVirtualAccounts(sync = false): Promise<VirtualAccountRow[]> {
  const res = await apiRequest<{ accounts: VirtualAccountRow[] }>(
    `/api/virtual-accounts?sync=${sync}`,
  )
  return res.accounts ?? []
}

export async function createVirtualAccount(payload: {
  wallet_id: string
  schema_in: string
  currency_in: string
  currency_out?: string
  rail_out?: string | null
}): Promise<VirtualAccountRow> {
  return apiRequest<VirtualAccountRow>('/api/virtual-accounts', {
    method: 'POST',
    body: payload,
  })
}

export async function getVirtualAccount(
  accountId: string,
  refresh = false,
): Promise<VirtualAccountRow> {
  return apiRequest<VirtualAccountRow>(
    `/api/virtual-accounts/${encodeURIComponent(accountId)}?refresh=${refresh}`,
  )
}

// ---------- Recipients & Transfers ----------

export async function listRecipients(sync = false): Promise<RecipientRow[]> {
  const res = await apiRequest<{ recipients: RecipientRow[] }>(`/api/recipients?sync=${sync}`)
  return res.recipients ?? []
}

export async function createRecipient(payload: {
  name: string
  is_external?: boolean
  details: Record<string, unknown>
}): Promise<RecipientRow> {
  return apiRequest<RecipientRow>('/api/recipients', { method: 'POST', body: payload })
}

export async function quoteTransfer(
  payload: TransferEstimateOrQuoteRequest,
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>('/api/transfers/quote', {
    method: 'POST',
    body: payload,
  })
}

export async function createTransfer(payload: {
  quote_token: string
  recipient_id: string
  source_wallet_id?: string | null
  memo?: string | null
  external_id: string
}): Promise<CreateTransferResponse> {
  return apiRequest<CreateTransferResponse>('/api/transfers', {
    method: 'POST',
    body: payload,
  })
}

export async function listTransfers(sync = false): Promise<TransferRow[]> {
  const res = await apiRequest<{ transfers: TransferRow[] }>(`/api/transfers?sync=${sync}`)
  return res.transfers ?? []
}

// ---------- FX Quotes ----------

export async function getFxMarkets(): Promise<FxMarket[]> {
  const res = await apiRequest<unknown>('/api/fx/markets', { auth: false })
  return extractList(res, 'markets', 'items') as FxMarket[]
}

export async function getFxQuote(payload: {
  currency_in: string
  currency_out: string
  amount_in?: string
  amount_out?: string
}): Promise<FxQuote> {
  return apiRequest<FxQuote>('/api/fx/quote', {
    method: 'POST',
    body: payload,
    auth: false,
  })
}

// ---------- Sandbox Helpers (only active when backend sandbox tools enabled) ----------

export async function sandboxApproveKyc(): Promise<void> {
  await apiRequest('/api/dev/kyc/approve', { method: 'POST', body: {} })
}
