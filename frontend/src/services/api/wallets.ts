/* ============================================================
   F&L services — wallets & balances endpoints (src/services/api/wallets.ts)
   ============================================================ */

import type { WalletRow } from '../../types/money'
import { apiRequest } from './client'

export async function listWallets(sync = false): Promise<WalletRow[]> {
  const res = await apiRequest<{ wallets: WalletRow[] }>(`/api/wallets?sync=${sync}`)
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
