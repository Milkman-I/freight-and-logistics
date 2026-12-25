/* ============================================================
   F&L services — recipients & transfers endpoints (src/services/api/transfers.ts)
   ============================================================ */

import type {
  CreateTransferResponse,
  RecipientRow,
  TransferInformationRequest,
  TransferQuoteRequest,
  TransferRow,
} from '../../types/money'
import { apiRequest } from './client'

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

export async function deleteRecipient(recipientId: string): Promise<void> {
  await apiRequest(`/api/recipients/${encodeURIComponent(recipientId)}`, {
    method: 'DELETE',
  })
}

export async function estimateTransfer(
  payload: TransferQuoteRequest,
  signal?: AbortSignal,
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>('/api/transfers/estimate', {
    method: 'POST',
    body: payload,
    signal,
  })
}

export async function quoteTransfer(
  payload: TransferQuoteRequest,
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
  purpose_code?: string | null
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

export async function listTransferInformationRequests(
  transferId: string,
): Promise<TransferInformationRequest[]> {
  const res = await apiRequest<{ information_requests: TransferInformationRequest[] }>(
    `/api/transfers/${encodeURIComponent(transferId)}/information-requests`,
  )
  return res.information_requests ?? []
}

export async function getTransferFundingAddress(transferId: string): Promise<{
  address?: string
  details?: { address?: string; schema?: string }
  source_amount?: string | null
  destination_amount?: string | null
}> {
  return apiRequest<{
    address?: string
    details?: { address?: string; schema?: string }
    source_amount?: string | null
    destination_amount?: string | null
  }>(`/api/transfers/${encodeURIComponent(transferId)}/funding-address`, {
    method: 'POST',
    body: {},
  })
}
