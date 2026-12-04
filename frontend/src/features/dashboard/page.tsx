/*
  features/dashboard — OpenDue-inspired treasury workspace wired to live FastAPI
  backend & Supabase Auth: Balance card, StatCards, Cashflow, History, Bank Account
  Details, Linked Wallets, and SendModal with instant cache & background auto-sync.
*/

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import { useNavigate } from 'react-router-dom'
import { AppRail } from '../../components/AppRail'
import { I, ICONS } from '../../components/icons'
import {
  Kicker,
  type Notice,
  NoticeBanner,
  PillButton,
  SectionCard,
  StatusPill,
} from '../../components/ui'
import { getOnboardingStatus, getVirtualAccount } from '../../services/api'
import { readCache, writeCache } from '../../services/cache'
import { fetchDashboardMoney } from '../../services/money'
import { fetchProfile } from '../../services/profiles'
import type {
  OnboardingStatus,
  RecipientRow,
  TransferRow,
  VirtualAccountRow,
  WalletRow,
} from '../../types/money'
import type { UserProfile } from '../../types/user'
import { isSettled, money, toMajor } from '../../utils/format'
import { AccountDetails } from './components/AccountDetails'
import { Cashflow } from './components/Cashflow'
import { History, type TypeFilter } from './components/History'
import { KycStrip } from './components/KycStrip'
import { SendModal } from './components/SendModal'
import { StatCard } from './components/StatCard'

type DashboardCache = {
  profile: UserProfile | null
  onboarding: OnboardingStatus | null
  wallets: WalletRow[]
  accounts: VirtualAccountRow[]
  txns: TransferRow[]
  recipients: RecipientRow[]
  balances: Record<string, number>
}

const SYNC_COOLDOWN_MS = 5_000
const AUTO_SYNC_INTERVAL_MS = 25_000

export function Dashboard({ session }: { session: Session }) {
  const navigate = useNavigate()
  const user = session.user
  const fullName = (user.user_metadata?.full_name as string) ?? user.email ?? 'F&L User'
  const [anchorTs] = useState(() => Date.now())
  const [initialCache] = useState(() => readCache<DashboardCache>(user.id, 'dashboard'))

  const [profile, setProfile] = useState<UserProfile | null>(initialCache?.profile ?? null)
  const [onboarding, setOnboarding] = useState<OnboardingStatus | null>(
    initialCache?.onboarding ?? null,
  )
  const [wallets, setWallets] = useState<WalletRow[]>(initialCache?.wallets ?? [])
  const [accounts, setAccounts] = useState<VirtualAccountRow[]>(initialCache?.accounts ?? [])
  const [txns, setTxns] = useState<TransferRow[]>(initialCache?.txns ?? [])
  const [recipients, setRecipients] = useState<RecipientRow[]>(initialCache?.recipients ?? [])
  const [balances, setBalances] = useState<Record<string, number>>(initialCache?.balances ?? {})
  const [loading, setLoading] = useState(!initialCache)
  const [syncing, setSyncing] = useState(false)
  const [showDetails, setShowDetails] = useState(false)
  const [showSend, setShowSend] = useState(false)
  const [query, setQuery] = useState('')
  const [typeFilter, setTypeFilter] = useState<TypeFilter>('all')
  const [notice, setNotice] = useState<Notice | null>(null)
  const [copiedWalletId, setCopiedWalletId] = useState<string | null>(null)

  const inFlightRef = useRef(false)
  const lastSyncRef = useRef(0)

  const load = useCallback(
    async (sync = false, force = false) => {
      const now = Date.now()
      if (inFlightRef.current) return
      if (!force && sync && now - lastSyncRef.current < SYNC_COOLDOWN_MS) return

      inFlightRef.current = true
      if (sync) setSyncing(true)
      try {
        const [prof, onb, moneyData] = await Promise.all([
          fetchProfile(user.id).catch(() => null),
          getOnboardingStatus(sync).catch(() => null),
          fetchDashboardMoney(sync),
        ])
        setProfile(prof)
        setOnboarding(onb)
        setWallets(moneyData.wallets)
        setAccounts(moneyData.accounts)
        setTxns(moneyData.transfers)
        setRecipients(moneyData.recipients)
        setBalances(moneyData.balanceMap)
        writeCache<DashboardCache>(user.id, 'dashboard', {
          profile: prof,
          onboarding: onb,
          wallets: moneyData.wallets,
          accounts: moneyData.accounts,
          txns: moneyData.transfers,
          recipients: moneyData.recipients,
          balances: moneyData.balanceMap,
        })
        lastSyncRef.current = Date.now()
      } finally {
        inFlightRef.current = false
        setLoading(false)
        setSyncing(false)
      }
    },
    [user.id],
  )

  useEffect(() => {
    let cancelled = false
    const bootstrap = async () => {
      if (!initialCache) {
        await load(false, true)
      }
      if (!cancelled) {
        await load(true, !initialCache)
      }
    }
    void bootstrap()

    const onFocusOrVisible = () => {
      if (document.visibilityState === 'visible') {
        void load(true, false)
      }
    }
    window.addEventListener('focus', onFocusOrVisible)
    document.addEventListener('visibilitychange', onFocusOrVisible)

    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void load(true, false)
      }
    }, AUTO_SYNC_INTERVAL_MS)

    return () => {
      cancelled = true
      window.removeEventListener('focus', onFocusOrVisible)
      document.removeEventListener('visibilitychange', onFocusOrVisible)
      window.clearInterval(timer)
    }
  }, [load, initialCache])

  useEffect(() => {
    const h = window.location.hash
    if (!h || h.length < 2) return
    const el = document.getElementById(h.slice(1))
    if (el) requestAnimationFrame(() => el.scrollIntoView({ behavior: 'smooth' }))
  }, [loading])

  async function handleRefreshAccount(accountId: string) {
    setNotice(null)
    try {
      const updated = await getVirtualAccount(accountId, true)
      setAccounts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)))
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not refresh virtual account.',
      })
    }
  }

  async function copyWalletAddress(walletId: string, address: string) {
    await navigator.clipboard.writeText(address)
    setCopiedWalletId(walletId)
    window.setTimeout(() => setCopiedWalletId((cur) => (cur === walletId ? null : cur)), 1800)
  }

  const yearAgo = useMemo(() => new Date(anchorTs - 365 * 864e5).toISOString(), [anchorTs])
  const settled = useMemo(() => txns.filter(isSettled), [txns])
  const depositYear = settled.filter((t) => t.direction === 'in' && t.created_at >= yearAgo)
  const sendYear = settled.filter((t) => t.direction === 'out' && t.created_at >= yearAgo)

  const balanceEntries = Object.entries(balances)
  const primaryCurrency =
    balances.USDC !== undefined
      ? 'USDC'
      : balances.EURC !== undefined
        ? 'EURC'
        : balances.USD !== undefined
          ? 'USD'
          : balanceEntries[0]?.[0] ?? 'USDC'
  const totalBalance = money(balances[primaryCurrency] ?? 0, primaryCurrency)

  const chip = useMemo(() => {
    const now = new Date(anchorTs)
    const thisMonth = `${now.getFullYear()}-${now.getMonth()}`
    const prevMonth = `${now.getFullYear()}-${now.getMonth() - 1}`
    const [cur, prev] = [thisMonth, prevMonth].map((k) =>
      settled
        .filter((t) => {
          const d = new Date(t.created_at)
          return t.direction === 'in' && `${d.getFullYear()}-${d.getMonth()}` === k
        })
        .reduce((a, t) => a + t.amount_minor, 0),
    )
    if (cur > 0 && prev > 0) {
      const pct = Math.round(((cur - prev) / prev) * 100)
      return `${pct >= 0 ? '+' : ''}${pct}%`
    }
    return null
  }, [settled, anchorTs])

  const q = query.trim().toLowerCase()
  const visible = txns
    .filter((t) => {
      if (typeFilter !== 'all' && t.direction !== typeFilter) return false
      if (!q) return true
      return (
        t.description.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q) ||
        t.id.toLowerCase().includes(q)
      )
    })
    .slice(0, 8)

  const kyc = onboarding?.kyc_status ?? profile?.kyc_status ?? null
  const tosStatus = onboarding?.tos_status ?? profile?.tos_status ?? 'pending'
  const isVerified = kyc === 'approved' && tosStatus === 'accepted'
  const openKyc = () => navigate('/kyc')
  const settlementRail = accounts[0]?.rail_out || 'base-sepolia'

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper">
        <div className="h-9 w-9 animate-pulse rounded-full bg-[#9FE870]/40" />
      </div>
    )
  }

  return (
    <div className="page-enter min-h-screen bg-paper pb-24 text-ink md:pb-14">
      <AppRail active="home" />

      <div className="mx-auto max-w-7xl px-5 pt-8 md:px-8">
        {/* Page Header + Action Bar */}
        <div className="flex flex-col gap-5 border-b border-line pb-7 md:flex-row md:items-end md:justify-between">
          <div>
            <Kicker>Treasury Overview</Kicker>
            <h1 className="mt-3 flex flex-wrap items-center gap-3 text-3xl font-black tracking-[-0.035em] text-ink sm:text-4xl">
              {profile ? `Hi ${fullName.split(' ')[0]}` : 'Treasury Overview'}
              {chip && (
                <span className="rounded-full bg-lime px-3 py-1 text-xs font-bold text-on-lime">
                  inflow {chip}
                </span>
              )}
            </h1>
            <p className="mt-1.5 text-sm text-muted">
              Virtual bank rails, wallet balances, and cross-border settlements
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <span
              className="inline-flex h-10 items-center gap-2 rounded-full border border-line bg-fog px-3.5 text-[11px] font-bold uppercase tracking-[0.08em] text-muted"
              aria-live="polite"
            >
              <span
                className={`h-2 w-2 rounded-full bg-[#5B8A1E] ${syncing ? 'animate-pulse' : ''}`}
                aria-hidden
              />
              {syncing ? 'Auto-syncing' : 'Live'}
            </span>

            <div className="relative hidden sm:block">
              <svg
                viewBox="0 0 24 24"
                className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
                fill="none"
                stroke="currentColor"
                strokeWidth={2}
                strokeLinecap="round"
                aria-hidden
              >
                <circle cx={11} cy={11} r={7} />
                <path d="m20 20-3.5-3.5" />
              </svg>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search activity"
                className="h-11 w-56 rounded-full border border-line bg-fog pl-10 pr-4 text-sm text-ink outline-none placeholder:text-muted focus:border-moss focus:bg-paper"
              />
            </div>

            {isVerified && (
              <PillButton onClick={() => setShowSend(true)}>Send money</PillButton>
            )}
          </div>
        </div>

        {kyc && (
          <KycStrip
            kyc={kyc}
            tosStatus={tosStatus}
            openTasksCount={onboarding?.open_tasks_count ?? 0}
            accountsReady={accounts.length > 0}
            onOpenKyc={openKyc}
          />
        )}

        <NoticeBanner
          notice={notice}
          onDismiss={() => setNotice(null)}
          className="mt-5"
        />

        <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_390px]">
          <main className="min-w-0">
            {/* Hero Balance Card + Received / Sent Stats */}
            <div className="grid grid-cols-1 gap-5 xl:grid-cols-[1.25fr_1fr]">
              <div className="relative overflow-hidden rounded-[32px] border border-[#33461F] bg-[#163300] p-7 text-[#F4FAEB]">
                <div
                  aria-hidden
                  className="pointer-events-none absolute inset-0"
                  style={{
                    background:
                      'radial-gradient(60% 70% at 95% 0%, rgba(159,232,112,0.2) 0%, rgba(22,51,0,0) 70%)',
                  }}
                />
                <div className="relative">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#C9E3AE]">
                      Total Wallet Balance
                    </span>
                    <span className="rounded-full bg-[#244711] px-3 py-1 text-[11px] font-bold text-[#9FE870]">
                      {settlementRail}
                    </span>
                  </div>
                  <p className="mt-3 font-mono text-3xl font-extrabold tracking-tight text-[#F4FAEB] tabular-nums sm:text-4xl">
                    {totalBalance}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2 text-xs text-[#C9E3AE]">
                    {balanceEntries.length === 0 ? (
                      <span>No settled wallet balances yet</span>
                    ) : (
                      balanceEntries.map(([c, amt]) => (
                        <span
                          key={c}
                          className="rounded-full border border-[#33461F] bg-[#12260A] px-3 py-1 font-mono font-semibold"
                        >
                          {money(amt, c)}
                        </span>
                      ))
                    )}
                  </div>
                  <div className="mt-6 flex flex-wrap gap-2.5">
                    <PillButton
                      variant="lime"
                      size="sm"
                      onClick={() => (isVerified ? setShowSend(true) : openKyc())}
                    >
                      {isVerified ? 'Send money' : 'Complete verification'}
                    </PillButton>
                    <button
                      type="button"
                      onClick={openKyc}
                      className="inline-flex h-9 items-center rounded-full border border-[#33461F] bg-[#12260A] px-4 text-[11px] font-bold uppercase tracking-[0.08em] text-[#E9F5DF] transition-colors hover:border-[#9FE870]/60"
                    >
                      Add money / Setup
                    </button>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <StatCard
                  title="Received (12m)"
                  value={
                    '$' +
                    depositYear
                      .reduce((a, t) => a + toMajor(t.amount_minor, t.currency), 0)
                      .toLocaleString('en-US', { maximumFractionDigits: 2 })
                  }
                  sub="Settled incoming rails"
                  icon={<I d={ICONS.inArrow} className="h-4 w-4" />}
                />
                <StatCard
                  title="Sent out (12m)"
                  value={
                    '$' +
                    sendYear
                      .reduce((a, t) => a + toMajor(t.amount_minor, t.currency), 0)
                      .toLocaleString('en-US', { maximumFractionDigits: 2 })
                  }
                  sub="Settled global payouts"
                  icon={<I d={ICONS.outArrow} className="h-4 w-4" />}
                />
              </div>
            </div>

            <Cashflow transactions={txns} />

            <History
              visible={visible}
              hasAny={txns.length > 0}
              query={query}
              onQuery={setQuery}
              typeFilter={typeFilter}
              onTypeFilter={setTypeFilter}
            />
          </main>

          <aside className="min-w-0 space-y-6">
            <AccountDetails
              accounts={accounts}
              kyc={kyc}
              showDetails={showDetails}
              onToggle={() => setShowDetails(!showDetails)}
              onOpenKyc={openKyc}
              onRefresh={(id) => void handleRefreshAccount(id)}
            />

            {/* Linked Wallets Sidebar Card */}
            <SectionCard
              title="Linked Wallets"
              action={
                <PillButton variant="secondary" size="sm" onClick={openKyc}>
                  Manage
                </PillButton>
              }
            >
              {wallets.length === 0 ? (
                <p className="mt-5 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs leading-relaxed text-muted">
                  No settlement wallet yet — create a 1-click Due MPC Vault or connect your 0x
                  address on Setup.
                </p>
              ) : (
                <div className="mt-5 space-y-2.5">
                  {wallets.map((w) => (
                    <div
                      key={w.id}
                      className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 px-4 py-3"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-ink">
                            {w.kind === 'due_vault'
                              ? 'Due MPC Vault'
                              : `External (${w.network_family})`}
                          </span>
                          {w.is_primary && <StatusPill tone="ok">Primary</StatusPill>}
                        </div>
                        <p className="mt-0.5 truncate font-mono text-[11px] text-muted">
                          {w.address}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => void copyWalletAddress(w.id, w.address)}
                        className="rounded-full border border-line bg-paper px-3 py-1 text-[11px] font-bold text-ink transition-colors hover:bg-spring"
                      >
                        {copiedWalletId === w.id ? 'Copied' : 'Copy'}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </SectionCard>
          </aside>
        </div>
      </div>

      {showSend && (
        <SendModal
          wallets={wallets}
          recipients={recipients}
          settlementRail={settlementRail}
          onClose={() => setShowSend(false)}
          onCreated={() => load(true, true)}
        />
      )}
    </div>
  )
}
