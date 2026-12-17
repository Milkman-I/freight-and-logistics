/* ============================================================
   F&L services — virtual bank accounts endpoints (src/services/api/virtualAccounts.ts)
   ============================================================ */

import type { VirtualAccountRow } from '../../types/money'
import { apiRequest, extractList } from './client'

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

export async function getVirtualAccountMicroDeposits(
  accountId: string,
): Promise<Record<string, unknown>[]> {
  const res = await apiRequest<unknown>(
    `/api/virtual-accounts/${encodeURIComponent(accountId)}/micro-deposits`,
  )
  return extractList(res, 'items', 'transactions') as Record<string, unknown>[]
}
