/*
  features/dashboard — treasury workspace wired to FastAPI Auth & API
  with instant cache hydration.
*/

import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Icon, ICONS } from '../../components/icons'
import { AppRail } from '../../components/layout/AppRail'
import {
  BlockedAccountCard,
  Kicker,
  useNoticeToast,
} from '../../components/ui'
import type { AuthSession } from '../../services/auth'
import { SendModal } from '../transfers/components/SendModal'
import { AccountDetails } from './components/AccountDetails'
import { BalanceHeroCard } from './components/BalanceHeroCard'
import { Cashflow } from './components/Cashflow'
import { History, type TypeFilter } from './components/History'
import { KycStrip } from './components/KycStrip'
import { StatCard } from './components/StatCard'
import { WalletsSummaryCard } from './components/WalletsSummaryCard'
import { useDashboardData } from './useDashboardData'

export function Dashboard({ session }: { session: AuthSession }) {
  const navigate = useNavigate()
  const location = useLocation()
  const user = session.user
  const fullName = user.full_name.trim() || user.email || 'F&L User'

  const [showDetails, setShowDetails] = useState(false)
  const [showSend, setShowSend] = useState(false)
  const [query, setQuery] = useState('')
  const [typeFilter, setTypeFilter] = useState<TypeFilter>('all')

  const {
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
  } = useDashboardData(user.id)

  useNoticeToast(notice, () => setNotice(null))

  useEffect(() => {
    const h = location.hash
    if (!h || h.length < 2) return
    const el = document.getElementById(h.slice(1))
    if (el) requestAnimationFrame(() => el.scrollIntoView({ behavior: 'smooth' }))
  }, [loading, location.hash])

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

  const openKyc = () => navigate('/kyc')

  if (loading) {
    return (
      <div className="min-h-screen bg-paper pb-24 text-ink md:pb-14">
        <AppRail active="home" />
        <div className="mx-auto max-w-7xl px-5 pt-8 md:px-8">
          <div className="border-b border-line pb-7">
            <div className="h-5 w-32 animate-pulse rounded-full bg-fog" />
            <div className="mt-3 h-9 w-56 animate-pulse rounded-xl bg-fog" />
            <div className="mt-2 h-4 w-72 animate-pulse rounded-full bg-fog" />
          </div>
          <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_390px]">
            <div className="space-y-5">
              <div className="h-44 animate-pulse rounded-2xl border border-line bg-fog/60" />
              <div className="h-56 animate-pulse rounded-2xl border border-line bg-fog/60" />
            </div>
            <div className="space-y-5">
              <div className="h-64 animate-pulse rounded-2xl border border-line bg-fog/60" />
              <div className="h-40 animate-pulse rounded-2xl border border-line bg-fog/60" />
            </div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-paper pb-24 text-ink md:pb-14">
      <AppRail active="home" />

      <div className="mx-auto max-w-7xl px-5 pt-8 md:px-8">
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
            <div className="relative hidden sm:block">
              <Icon
                d={ICONS.search}
                strokeWidth={2}
                className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
              />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search activity"
                className="h-11 w-56 rounded-full border border-line bg-fog pl-10 pr-4 text-sm text-ink outline-none placeholder:text-muted focus:border-moss focus:bg-paper"
              />
            </div>
          </div>
        </div>

        {isBlocked ? (
          <BlockedAccountCard />
        ) : (
          kyc && (
            <KycStrip
              kyc={kyc}
              tosStatus={tosStatus}
              openTasksCount={onboarding?.open_tasks_count ?? 0}
              accountsReady={accounts.length > 0}
              onOpenKyc={openKyc}
            />
          )
        )}

        <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_390px]">
          <main className="min-w-0">
            <div className="grid grid-cols-1 gap-5 xl:grid-cols-[1.25fr_1fr]">
              <BalanceHeroCard
                settlementRail={settlementRail}
                settlementCurrency={settlementCurrency}
                totalBalance={totalBalance}
                isVerified={isVerified}
                onSendMoney={() => setShowSend(true)}
                onOpenKyc={openKyc}
              />

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <StatCard
                  title="Received (12m)"
                  value={'$' + inflowYearUsd.toLocaleString('en-US', { maximumFractionDigits: 2 })}
                  sub="Settled incoming rails (USD eq.)"
                  icon={<Icon d={ICONS.inArrow} className="h-4 w-4" />}
                />
                <StatCard
                  title="Sent out (12m)"
                  value={'$' + outflowYearUsd.toLocaleString('en-US', { maximumFractionDigits: 2 })}
                  sub="Settled global payouts (USD eq.)"
                  icon={<Icon d={ICONS.outArrow} className="h-4 w-4" />}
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
              refreshingAccountId={refreshingAccountId}
              onCheckMicroDeposits={(id) => void handleCheckMicroDeposits(id)}
            />

            <WalletsSummaryCard wallets={wallets} onOpenKyc={openKyc} />
          </aside>
        </div>
      </div>

      {showSend && (
        <SendModal
          wallets={wallets}
          recipients={recipients}
          settlementRail={payoutRail}
          settlementCurrency={payoutCurrency}
          onClose={() => setShowSend(false)}
          onCreated={reload}
        />
      )}
    </div>
  )
}
