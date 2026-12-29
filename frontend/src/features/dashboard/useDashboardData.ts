/* ============================================================
   useDashboardData — cache hydration, virtual account actions,
   and summary metrics for Dashboard.
   ============================================================ */

import { useCallback, useMemo, useState } from 'react'
import type { Notice } from '../../components/ui'
import { useRefresh } from '../../hooks/useRefresh'
import {
  getOnboardingStatus,
  getRuntimeConfig,
  getVirtualAccount,
  getVirtualAccountMicroDeposits,
} from '../../services/api'
import { readCache, writeCache } from '../../services/cache'
import { fetchDashboardMoney } from '../../services/money'
import { fetchProfile } from '../../services/profiles'
import type {
  OnboardingStatus,
  RecipientRow,
  RuntimeConfig,
  TransferRow,
  VirtualAccountRow,
  WalletRow,
} from '../../types/money'
import type { UserProfile } from '../../types/user'
import { isSettled, money, monthKey, sumSettledUsd, usdMajor } from '../../utils/format'
import { isBlockedProfile } from '../../utils/status'

type DashboardCache = {
  profile: UserProfile | null
  onboarding: OnboardingStatus | null
  runtimeConfig: RuntimeConfig | null
  wallets: WalletRow[]
  accounts: VirtualAccountRow[]
  txns: TransferRow[]
  recipients: RecipientRow[]
  balances: Record<string, number>
}

export function useDashboardData(userId: string) {
  const [anchorTs] = useState(() => Date.now())
  const [initialCache] = useState(() => readCache<DashboardCache>(userId, 'dashboard'))

  const [profile, setProfile] = useState<UserProfile | null>(initialCache?.profile ?? null)
  const [onboarding, setOnboarding] = useState<OnboardingStatus | null>(
    initialCache?.onboarding ?? null,
  )
  const [runtimeConfig, setRuntimeConfig] = useState<RuntimeConfig | null>(
    initialCache?.runtimeConfig ?? null,
  )
  const [wallets, setWallets] = useState<WalletRow[]>(initialCache?.wallets ?? [])
  const [accounts, setAccounts] = useState<VirtualAccountRow[]>(initialCache?.accounts ?? [])
  const [txns, setTxns] = useState<TransferRow[]>(initialCache?.txns ?? [])
  const [recipients, setRecipients] = useState<RecipientRow[]>(initialCache?.recipients ?? [])
  const [balances, setBalances] = useState<Record<string, number>>(initialCache?.balances ?? {})
  const [loading, setLoading] = useState(!initialCache)
  const [refreshingAccountId, setRefreshingAccountId] = useState<string | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)

  const load = useCallback(async () => {
    try {
      const prof = await fetchProfile(userId).catch(() => null)
      setProfile(prof)
      if (isBlockedProfile(prof)) {
        return
      }
      const [onb, cfg, moneyData] = await Promise.all([
        getOnboardingStatus().catch(() => null),
        getRuntimeConfig(),
        fetchDashboardMoney(),
      ])
        setOnboarding(onb)
        setRuntimeConfig(cfg)
        setWallets(moneyData.wallets)
        setAccounts(moneyData.accounts)
        setTxns(moneyData.transfers)
        setRecipients(moneyData.recipients)
        setBalances(moneyData.balanceMap)
        writeCache<DashboardCache>(userId, 'dashboard', {
          profile: prof,
          onboarding: onb,
          runtimeConfig: cfg,
          wallets: moneyData.wallets,
          accounts: moneyData.accounts,
          txns: moneyData.transfers,
          recipients: moneyData.recipients,
          balances: moneyData.balanceMap,
        })
      } catch (err) {
        setNotice({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Could not load dashboard data.',
        })
      } finally {
        setLoading(false)
      }
    },
    [userId],
  )

  useRefresh(load)

  const reload = load

  async function handleRefreshAccount(accountId: string) {
    setNotice(null)
    setRefreshingAccountId(accountId)
    try {
      const updated = await getVirtualAccount(accountId)
      setAccounts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)))
      if (updated.status === 'active') {
        setNotice({ kind: 'success', message: 'Bank account details are now active.' })
      } else {
        setNotice({
          kind: 'info',
          message: 'Account is still provisioning — details will appear automatically once ready.',
        })
      }
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not refresh virtual account.',
      })
    } finally {
      setRefreshingAccountId((curr) => (curr === accountId ? null : curr))
    }
  }

  async function handleCheckMicroDeposits(accountId: string) {
    setNotice(null)
    try {
      const items = await getVirtualAccountMicroDeposits(accountId)
      if (items.length === 0) {
        setNotice({ kind: 'info', message: 'No micro-deposits received on this account yet.' })
      } else {
        const latest = items[0]
        const amount = latest.amount
          ? `${String(latest.amount)} ${String(latest.currency || '')}`.trim()
          : 'received'
        setNotice({
          kind: 'success',
          message: `Found ${items.length} virtual account transaction(s) (latest: ${amount}).`,
        })
      }
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not check micro-deposits.',
      })
    }
  }

  const yearAgo = useMemo(() => new Date(anchorTs - 365 * 864e5).toISOString(), [anchorTs])
  const inflowYearUsd = useMemo(() => sumSettledUsd(txns, 'in', yearAgo), [txns, yearAgo])
  const outflowYearUsd = useMemo(() => sumSettledUsd(txns, 'out', yearAgo), [txns, yearAgo])

  const isBlocked = isBlockedProfile(profile)
  const kyc = onboarding?.kyc_status ?? profile?.kyc_status ?? null
  const tosStatus = onboarding?.tos_status ?? profile?.tos_status ?? 'pending'
  const isVerified = !isBlocked && kyc === 'approved' && tosStatus === 'accepted'
  const settlementRail = runtimeConfig?.default_settlement_rail || 'avalanche'
  const settlementCurrency = runtimeConfig?.default_settlement_currency || 'USDC'
  const payoutRail = runtimeConfig?.default_payout_rail || settlementRail
  const payoutCurrency = runtimeConfig?.default_payout_currency || settlementCurrency

  const balanceEntries = Object.entries(balances)
  const primaryCurrency = settlementCurrency.toUpperCase()
  const totalBalance = money(balances[primaryCurrency] ?? 0, primaryCurrency)

  const chip = useMemo(() => {
    const now = new Date(anchorTs)
    const prevDate = new Date(now.getFullYear(), now.getMonth() - 1, 1)
    const thisMonth = monthKey(now)
    const prevMonth = monthKey(prevDate)
    const settledIn = txns.filter((t) => t.direction === 'in' && isSettled(t))
    const [cur, prev] = [thisMonth, prevMonth].map((k) =>
      settledIn
        .filter((t) => monthKey(new Date(t.created_at)) === k)
        .reduce((a, t) => a + usdMajor(t), 0),
    )
    if (cur > 0 && prev > 0) {
      const pct = Math.round(((cur - prev) / prev) * 100)
      return `${pct >= 0 ? '+' : ''}${pct}%`
    }
    return null
  }, [txns, anchorTs])

  return {
    profile,
    onboarding,
    wallets,
    accounts,
    txns,
    recipients,
    loading,
    refreshingAccountId,
    notice,
    setNotice,
    reload,
    handleRefreshAccount,
    handleCheckMicroDeposits,
    inflowYearUsd,
    outflowYearUsd,
    balanceEntries,
    totalBalance,
    chip,
    isBlocked,
    kyc,
    tosStatus,
    isVerified,
    settlementRail,
    settlementCurrency,
    payoutRail,
    payoutCurrency,
  }
}
