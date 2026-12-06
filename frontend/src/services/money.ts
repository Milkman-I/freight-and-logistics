/* ============================================================
   F&L services — money aggregator (src/services/money.ts)
   Loads wallets, virtual accounts, transfers, recipients, and wallet balances.
   ============================================================ */

import { macroOf } from '../utils/format'
import {
  ApiError,
  getWalletBalance,
  listRecipients,
  listTransfers,
  listVirtualAccounts,
  listWallets,
} from './api'
import type { RecipientRow, TransferRow, VirtualAccountRow, WalletRow } from '../types/money'

type DashboardMoney = {
  wallets: WalletRow[]
  accounts: VirtualAccountRow[]
  transfers: TransferRow[]
  recipients: RecipientRow[]
  balanceMap: Record<string, number>
}

function swallowOnboardingPending<T>(fallback: T) {
  return (err: unknown): T => {
    if (err instanceof ApiError && err.status === 409 && err.code === 'onboarding_not_started') {
      return fallback
    }
    throw err
  }
}

type BalanceEntry = {
  token?: string
  currency?: string
  balance?: string | number
  amount?: string | number
}

function extractBalanceEntries(raw: unknown): BalanceEntry[] {
  if (Array.isArray(raw)) return raw as BalanceEntry[]
  if (raw && typeof raw === 'object') {
    const obj = raw as Record<string, unknown>
    for (const key of ['balances', 'items', 'tokens']) {
      if (Array.isArray(obj[key])) {
        return obj[key] as BalanceEntry[]
      }
    }
  }
  return []
}

export async function fetchDashboardMoney(sync = false): Promise<DashboardMoney> {
  const [wallets, accounts, transfers, recipients] = await Promise.all([
    listWallets(sync),
    listVirtualAccounts(sync).catch(swallowOnboardingPending<VirtualAccountRow[]>([])),
    listTransfers(sync).catch(swallowOnboardingPending<TransferRow[]>([])),
    listRecipients(sync).catch(swallowOnboardingPending<RecipientRow[]>([])),
  ])

  const balanceMap: Record<string, number> = {}
  const balanceResults = await Promise.all(
    wallets.filter((w) => w.due_wallet_id).map((w) => getWalletBalance(w.id).catch(() => null)),
  )

  for (const res of balanceResults) {
    for (const entry of extractBalanceEntries(res)) {
      const cur = String(entry.token ?? entry.currency ?? '').toUpperCase()
      const num = Number(entry.balance ?? entry.amount ?? 0)
      if (!cur || Number.isNaN(num) || num === 0) continue
      balanceMap[cur] = (balanceMap[cur] ?? 0) + Math.round(num * macroOf(cur))
    }
  }

  return { wallets, accounts, transfers, recipients, balanceMap }
}
