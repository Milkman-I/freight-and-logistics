/*
  features/kyc — /kyc, guided setup workspace for Individual KYC / Business KYB,
  Terms of Service, Compliance Tasks/RFIs, Wallets, and Bank Accounts.
*/

import { useCallback, useEffect, useRef, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import { useNavigate } from 'react-router-dom'
import { AppRail } from '../../components/AppRail'
import {
  BlockedAccountCard,
  Kicker,
  type Notice,
  NoticeBanner,
  StatusPill,
} from '../../components/ui'
import { useAutoSync } from '../../hooks/useAutoSync'
import {
  ApiError,
  createOnboardingAccount,
  createVaultWallet,
  createVirtualAccount,
  getAvailableBankChannels,
  getComplianceTasks,
  getKycLink,
  getOnboardingStatus,
  getRfiLink,
  getRuntimeConfig,
  getSubmissionLink,
  getTosLink,
  linkExternalWallet,
  listVirtualAccounts,
  listWallets,
  requestEndorsement,
  sandboxApproveKyc,
} from '../../services/api'
import { readCache, writeCache } from '../../services/cache'
import { fetchProfile } from '../../services/profiles'
import type {
  AvailableBankChannel,
  ComplianceTask,
  EndorsementSummary,
  OnboardingStatus,
  RuntimeConfig,
  VirtualAccountRow,
  WalletRow,
} from '../../types/money'
import type { AccountType, UserProfile } from '../../types/user'
import { bankRailInfo } from '../../utils/accounts'
import { isEndorsementPending, statusTone } from '../../utils/status'
import { openExternalUrl } from '../../utils/url'
import { BankAccountsSection } from './components/BankAccountsSection'
import { FxQuotesSection } from './components/FxQuotesSection'
import { OnboardingForm } from './components/OnboardingForm'
import { ReadinessSidebar } from './components/ReadinessSidebar'
import { VerificationTasks } from './components/VerificationTasks'
import { WalletsSection } from './components/WalletsSection'

const KYC_LABEL: Record<UserProfile['kyc_status'], string> = {
  not_started: 'Not started',
  incomplete: 'Incomplete — finish your details',
  under_review: 'KYC pending review',
  approved: 'Verified',
  rejected: 'Verification failed',
}

type KycCache = {
  profile: UserProfile
  status: OnboardingStatus
  runtimeConfig: RuntimeConfig | null
  tasks: ComplianceTask[]
  endorsements: EndorsementSummary[]
  wallets: WalletRow[]
  accounts: VirtualAccountRow[]
  availableRails: AvailableBankChannel[]
}

export function KycPage({ session }: { session: Session }) {
  const navigate = useNavigate()
  const [initialCache] = useState(() => readCache<KycCache>(session.user.id, 'kyc'))
  const [profile, setProfile] = useState<UserProfile | null>(initialCache?.profile ?? null)
  const [status, setStatus] = useState<OnboardingStatus | null>(initialCache?.status ?? null)
  const [runtimeConfig, setRuntimeConfig] = useState<RuntimeConfig | null>(
    initialCache?.runtimeConfig ?? null,
  )
  const [tasks, setTasks] = useState<ComplianceTask[]>(initialCache?.tasks ?? [])
  const [endorsements, setEndorsements] = useState<EndorsementSummary[]>(
    initialCache?.endorsements ?? [],
  )
  const [wallets, setWallets] = useState<WalletRow[]>(initialCache?.wallets ?? [])
  const [accounts, setAccounts] = useState<VirtualAccountRow[]>(initialCache?.accounts ?? [])
  const [availableRails, setAvailableRails] = useState<AvailableBankChannel[]>(
    initialCache?.availableRails ?? [],
  )
  const [hostedKycUrl, setHostedKycUrl] = useState<string | null>(null)
  const [selectedWalletId, setSelectedWalletId] = useState(() => {
    const cachedWallets = initialCache?.wallets ?? []
    if (cachedWallets.length === 0) return ''
    return (cachedWallets.find((w) => w.is_primary) ?? cachedWallets[0]).id
  })
  const [loading, setLoading] = useState(!initialCache)
  const [loadFailed, setLoadFailed] = useState(false)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const hydratedRef = useRef(Boolean(initialCache))
  const awaitingReturnRef = useRef(false)

  const applySnapshot = useCallback((snap: KycCache) => {
    setProfile(snap.profile)
    setStatus(snap.status)
    if (snap.runtimeConfig) setRuntimeConfig(snap.runtimeConfig)
    setTasks(snap.tasks)
    setEndorsements(snap.endorsements)
    setWallets(snap.wallets)
    setAccounts(snap.accounts)
    setAvailableRails(snap.availableRails ?? [])
    if (snap.wallets.length > 0) {
      setSelectedWalletId((prev) =>
        prev && snap.wallets.some((w) => w.id === prev)
          ? prev
          : (snap.wallets.find((w) => w.is_primary) ?? snap.wallets[0]).id,
      )
    }
  }, [])

  const fetchSnapshot = useCallback(
    async (sync: boolean) => {
      const user = session.user
      if (!hydratedRef.current) {
        const cached = readCache<KycCache>(user.id, 'kyc')
        if (cached) {
          hydratedRef.current = true
          applySnapshot(cached)
        }
      }

      try {
        const p = await fetchProfile(user.id)
        if (p.status === 'blocked' || p.status === 'deactivated') {
          setProfile(p)
          setLoadFailed(false)
          return
        }
        const [st, cfg] = await Promise.all([
          getOnboardingStatus(sync),
          getRuntimeConfig().catch(() => null),
        ])
        const comp = st.due_account_id
          ? await getComplianceTasks(sync)
          : { tasks: [], endorsements: [] }

        const isReady = st.kyc_status === 'approved' && st.tos_status === 'accepted'
        const [nextWallets, nextAccounts, nextRails] = isReady
          ? await Promise.all([
              listWallets(sync),
              listVirtualAccounts(sync),
              getAvailableBankChannels(st.account_type ?? p?.account_type).catch(() => []),
            ])
          : [[], [], []]

        const snapshot: KycCache = {
          profile: p,
          status: st,
          runtimeConfig: cfg,
          tasks: comp.tasks,
          endorsements: comp.endorsements,
          wallets: nextWallets,
          accounts: nextAccounts,
          availableRails: nextRails,
        }
        applySnapshot(snapshot)
        hydratedRef.current = true
        writeCache(user.id, 'kyc', snapshot)
        setLoadFailed(false)
      } catch {
        setLoadFailed(true)
      } finally {
        setLoading(false)
      }
    },
    [session.user, applySnapshot],
  )

  const isBlocked = profile?.status === 'blocked' || profile?.status === 'deactivated'
  const kyc = status?.kyc_status ?? profile?.kyc_status ?? 'not_started'
  const tosAccepted = (status?.tos_status ?? profile?.tos_status) === 'accepted'
  const hasDueAccount = Boolean(status?.due_account_id ?? profile?.due_account_id)
  const kycApproved = kyc === 'approved'
  const verified = kycApproved && tosAccepted
  const hasPendingRail =
    endorsements.some((e) => isEndorsementPending(e.status)) ||
    accounts.some((a) => a.status === 'pending') ||
    tasks.length > 0

  const { run: reload } = useAutoSync(fetchSnapshot, {
    hasCache: Boolean(initialCache),
    intervalMs: 10_000,
    pollEnabled: hasDueAccount && (!verified || hasPendingRail),
  })

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    if (params.has('returned')) {
      window.history.replaceState({}, '', '/kyc')
      void reload(true, true)
    }

    const syncOnReturn = () => {
      if (document.visibilityState === 'visible' && awaitingReturnRef.current) {
        awaitingReturnRef.current = false
        void reload(true, true)
      }
    }

    window.addEventListener('focus', syncOnReturn)
    document.addEventListener('visibilitychange', syncOnReturn)
    return () => {
      window.removeEventListener('focus', syncOnReturn)
      document.removeEventListener('visibilitychange', syncOnReturn)
    }
  }, [reload])

  async function runAction(key: string, fn: () => Promise<void>, fallbackError: string) {
    setNotice(null)
    setBusyAction(key)
    try {
      await fn()
    } catch (err) {
      setNotice({ kind: 'error', message: err instanceof Error ? err.message : fallbackError })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleStartOnboarding(payload: {
    type: AccountType
    name: string
    country: string
    category: string
  }) {
    if (!payload.name.trim() || !payload.country || !payload.category) {
      setNotice({ kind: 'error', message: 'Please fill in your name, country, and category.' })
      return
    }
    await runAction(
      'onboard',
      async () => {
        const res = await createOnboardingAccount({
          ...payload,
          name: payload.name.trim(),
          kyc_return_url: `${window.location.origin}/kyc`,
        })
        if (res.kyc_url) setHostedKycUrl(res.kyc_url)
        setNotice({
          kind: 'success',
          message: 'Account created — complete Terms of Service and identity check.',
        })
        await reload(true, true)
      },
      'Failed to start onboarding.',
    )
  }

  async function handleOpenTos() {
    await runAction(
      'tos',
      async () => {
        const res = await getTosLink(`${window.location.origin}/kyc?returned=tos`)
        if (res.tos_url && openExternalUrl(res.tos_url)) {
          awaitingReturnRef.current = true
        } else {
          setNotice({ kind: 'error', message: 'Terms of Service URL is unavailable right now.' })
        }
      },
      'Could not fetch Terms link.',
    )
  }

  async function handleOpenKyc() {
    await runAction(
      'kyc',
      async () => {
        const res = await getKycLink(false)
        const url = res.kyc_url || hostedKycUrl
        if (url && openExternalUrl(url)) {
          setHostedKycUrl(url)
          awaitingReturnRef.current = true
        } else {
          setNotice({ kind: 'error', message: 'Verification link is not ready yet.' })
        }
      },
      'Could not fetch verification link.',
    )
  }

  async function handleOpenTask(t: ComplianceTask) {
    await runAction(
      `task-${t.submission_id}`,
      async () => {
        try {
          const res =
            t.is_video_id || !t.information_request_id
              ? await getSubmissionLink(t.submission_id)
              : await getRfiLink(t.information_request_id)
          if (openExternalUrl(res.url)) {
            awaitingReturnRef.current = true
          } else {
            setNotice({ kind: 'error', message: 'Compliance task URL is invalid.' })
          }
        } catch (err) {
          if (err instanceof ApiError && err.code === 'submission_not_open') {
            setNotice({ kind: 'info', message: err.message })
            await reload(true, true)
            return
          }
          throw err
        }
      },
      'Could not open compliance task.',
    )
  }

  async function handleSandboxApprove() {
    await runAction(
      'sandbox-approve',
      async () => {
        await sandboxApproveKyc()
        setNotice({ kind: 'success', message: 'Sandbox KYC approved — status synced.' })
        await reload(true, true)
      },
      'Sandbox approval failed.',
    )
  }

  async function handleProvisionVault() {
    if (wallets.some((w) => w.kind === 'due_vault')) {
      setNotice({
        kind: 'error',
        message: 'A Due MPC Vault is already created for this account and cannot be replaced.',
      })
      return
    }
    await runAction(
      'vault',
      async () => {
        await createVaultWallet()
        setNotice({ kind: 'success', message: 'Due MPC Vault provisioned.' })
        await reload(true, true)
      },
      'Failed to provision vault wallet.',
    )
  }

  async function handleLinkExternal(payload: {
    address: string
    network_family: 'evm' | 'starknet'
    set_primary: boolean
  }): Promise<boolean> {
    const addr = payload.address.trim()
    if (!addr) {
      setNotice({ kind: 'error', message: 'Enter a valid wallet address.' })
      return false
    }
    if (payload.network_family === 'evm' && !/^0x[a-fA-F0-9]{40}$/.test(addr)) {
      setNotice({
        kind: 'error',
        message: 'Enter a valid EVM address (0x followed by 40 hex characters).',
      })
      return false
    }
    if (payload.network_family === 'starknet' && !/^0x[a-fA-F0-9]{1,64}$/.test(addr)) {
      setNotice({
        kind: 'error',
        message: 'Enter a valid Starknet address starting with 0x.',
      })
      return false
    }
    if (wallets.some((w) => w.address.toLowerCase() === addr.toLowerCase())) {
      setNotice({
        kind: 'error',
        message: 'This wallet is already linked. Linked wallets cannot be changed or removed.',
      })
      return false
    }
    let ok = false
    await runAction(
      'ext-wallet',
      async () => {
        await linkExternalWallet({ ...payload, address: addr })
        setNotice({ kind: 'success', message: 'External wallet linked.' })
        await reload(true, true)
        ok = true
      },
      'Failed to link wallet.',
    )
    return ok
  }

  async function handleRequestOptionalEndorsement(code: string, rail: AvailableBankChannel) {
    const meta = bankRailInfo(rail.schema_in, rail.currency_in, rail.currency_out)
    setBusyAction(`endorsement-${code}`)
    try {
      const res = await requestEndorsement(code)
      if (res.open_submission_id) {
        const link = await getSubmissionLink(res.open_submission_id)
        openExternalUrl(link.url)
        setNotice({
          kind: 'info',
          message: `Complete the short ${rail.currency_in} named-account verification in the new tab — status updates automatically.`,
        })
        await reload(true, true)
        return
      }
      if (res.status === 'approved') {
        setNotice({
          kind: 'success',
          message: `Named ${meta.shortTitle} unlocked — click + Open to create your named account.`,
        })
        await reload(true, true)
        return
      }
      setNotice({
        kind: 'success',
        message: `Named ${meta.shortTitle} requested — status will update automatically once approved.`,
      })
      await reload(true, true)
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : `Could not request named ${meta.shortTitle}.`,
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleOpenBankAccount(rail: AvailableBankChannel) {
    setNotice(null)
    if (!selectedWalletId) {
      setNotice({ kind: 'error', message: 'Create or link a settlement wallet first.' })
      return
    }
    const meta = bankRailInfo(rail.schema_in, rail.currency_in, rail.currency_out)
    setBusyAction(`rail-${rail.schema_in}-${rail.currency_in}`)
    try {
      await createVirtualAccount({
        wallet_id: selectedWalletId,
        schema_in: rail.schema_in,
        currency_in: rail.currency_in,
        currency_out: rail.currency_out,
      })
      setNotice({ kind: 'success', message: `${meta.title} opened.` })
      await reload(true, true)
    } catch (err) {
      if (err instanceof ApiError && err.code === 'endorsement_required') {
        const missing = (err.fields?.missing_endorsements as string[] | undefined) ?? []
        if (missing.length === 0) {
          setNotice({
            kind: 'info',
            message: `${meta.title} access is still under review — we'll update automatically once approved.`,
          })
          return
        }
        try {
          const res = await requestEndorsement(missing[0])
          if (res.open_submission_id) {
            const link = await getSubmissionLink(res.open_submission_id)
            openExternalUrl(link.url)
            setNotice({
              kind: 'info',
              message: `Complete the short ${rail.currency_in} verification step in the new tab — status updates automatically.`,
            })
            await reload(true, true)
            return
          }
          if (res.status === 'approved') {
            await createVirtualAccount({
              wallet_id: selectedWalletId,
              schema_in: rail.schema_in,
              currency_in: rail.currency_in,
              currency_out: rail.currency_out,
            })
            setNotice({ kind: 'success', message: `${meta.title} opened.` })
            await reload(true, true)
            return
          }
          setNotice({
            kind: 'success',
            message: `${meta.title} access requested — your account will unlock automatically once approved.`,
          })
          await reload(true, true)
        } catch (reqErr) {
          setNotice({
            kind: 'error',
            message:
              reqErr instanceof Error ? reqErr.message : `Could not request ${meta.title} access.`,
          })
        }
      } else {
        setNotice({
          kind: 'error',
          message: err instanceof Error ? err.message : `Could not open ${meta.title}.`,
        })
      }
    } finally {
      setBusyAction(null)
    }
  }

  const stepperItems = [
    { n: '01', label: 'Profile', done: hasDueAccount, current: !hasDueAccount },
    { n: '02', label: 'Identity & ToS', done: verified, current: hasDueAccount && !verified },
    { n: '03', label: 'Wallets & Rails', done: verified && accounts.length > 0, current: verified },
  ]

  const checklist = [
    { label: 'Onboarding profile', done: hasDueAccount },
    { label: 'KYC / KYB approved', done: kycApproved },
    { label: 'Terms of Service accepted', done: tosAccepted },
    { label: 'Settlement wallet linked', done: wallets.length > 0 },
    { label: 'Virtual bank account opened', done: accounts.length > 0 },
  ]

  return (
    <main className="page-enter min-h-screen bg-paper pb-24 text-ink md:pb-16">
      <AppRail active="kyc" />

      <div className="mx-auto max-w-7xl px-5 pt-8 md:px-8">
        <div className="flex flex-col gap-6 border-b border-line pb-8 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-xl">
            <Kicker>Identity &amp; Account Setup</Kicker>
            <h1 className="mt-3 text-3xl font-black tracking-[-0.035em] text-ink sm:text-4xl">
              {verified ? 'Account verified & ready ✓' : 'Verify once, unlock global rails.'}
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              {verified
                ? accounts.length === 0
                  ? 'Provision your MPC Vault or link an external wallet, then open local or global bank rails.'
                  : 'All verification checks passed — manage your wallets and virtual bank accounts below.'
                : 'Complete profile setup, Terms of Service, and Sumsub verification to unlock global bank accounts.'}
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <StatusPill tone={statusTone(kyc)}>{KYC_LABEL[kyc]}</StatusPill>
              {hasDueAccount && (
                <StatusPill tone={tosAccepted ? 'ok' : 'warn'}>
                  ToS: {tosAccepted ? 'Accepted' : 'Pending'}
                </StatusPill>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:flex sm:flex-wrap sm:items-center">
            {stepperItems.map((step, i) => (
              <div key={step.n} className="flex items-center gap-2">
                <div
                  className={`flex w-full items-center gap-2 rounded-full px-4 py-2 text-xs font-bold whitespace-nowrap sm:w-auto ${
                    step.done
                      ? 'bg-[#D6F5C0] text-[#2E5B12]'
                      : step.current
                        ? 'bg-[#163300] text-[#9FE870]'
                        : 'border border-line bg-fog text-muted'
                  }`}
                >
                  <span className="font-mono">{step.done ? '✓' : step.n}</span>
                  <span>{step.label}</span>
                </div>
                {i < stepperItems.length - 1 && (
                  <span className="hidden h-px w-4 bg-line sm:inline-block" aria-hidden />
                )}
              </div>
            ))}
          </div>
        </div>

        {loadFailed && !profile && (
          <div className="mt-6 flex items-center gap-3 rounded-2xl border border-line bg-fog px-5 py-3.5 text-sm text-muted">
            Couldn&apos;t load your onboarding state.
            <button
              type="button"
              onClick={() => void reload(true, true)}
              className="font-bold text-moss underline underline-offset-2 dark:text-lime"
            >
              Retry
            </button>
          </div>
        )}

        <NoticeBanner notice={notice} onDismiss={() => setNotice(null)} className="mt-6" />

        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_360px]">
          <div className="min-w-0 space-y-6">
            {loading ? (
              <div className="rounded-3xl border border-line bg-paper p-6">
                <div className="h-5 w-48 animate-pulse rounded-full bg-fog" />
                <div className="mt-3 h-4 w-72 animate-pulse rounded-full bg-fog" />
                <div className="mt-6 h-11 w-full animate-pulse rounded-2xl bg-fog" />
                <div className="mt-4 grid grid-cols-2 gap-4">
                  <div className="h-11 animate-pulse rounded-2xl bg-fog" />
                  <div className="h-11 animate-pulse rounded-2xl bg-fog" />
                </div>
              </div>
            ) : isBlocked ? (
              <BlockedAccountCard />
            ) : (
              <>
                {!hasDueAccount && (
                  <OnboardingForm
                    initialLegalName={profile?.full_name ?? ''}
                    busy={busyAction !== null}
                    onSubmit={handleStartOnboarding}
                  />
                )}

                {hasDueAccount && (!verified || tasks.length > 0) && kyc !== 'rejected' && (
                  <VerificationTasks
                    tosAccepted={tosAccepted}
                    kycApproved={kycApproved}
                    tasks={tasks}
                    busyAction={busyAction}
                    showSandboxApprove={Boolean(runtimeConfig?.enable_sandbox_tools)}
                    onOpenTos={() => void handleOpenTos()}
                    onOpenKyc={() => void handleOpenKyc()}
                    onSandboxApprove={() => void handleSandboxApprove()}
                    onOpenTask={(t) => void handleOpenTask(t)}
                  />
                )}

                {verified && (
                  <WalletsSection
                    wallets={wallets}
                    busyAction={busyAction}
                    onProvisionVault={() => void handleProvisionVault()}
                    onLinkExternal={handleLinkExternal}
                  />
                )}

                <FxQuotesSection
                  verified={verified}
                  canEstimate={Boolean(status?.due_account_id)}
                />

                {verified && (
                  <BankAccountsSection
                    wallets={wallets}
                    selectedWalletId={selectedWalletId}
                    onSelectWallet={setSelectedWalletId}
                    accounts={accounts}
                    availableRails={availableRails}
                    endorsements={endorsements}
                    tasks={tasks}
                    busyAction={busyAction}
                    notice={notice}
                    onDismissNotice={() => setNotice(null)}
                    onOpenBankAccount={(rail) => void handleOpenBankAccount(rail)}
                    onRequestEndorsement={(code, rail) =>
                      void handleRequestOptionalEndorsement(code, rail)
                    }
                    onResumeTask={(task) => void handleOpenTask(task)}
                  />
                )}
              </>
            )}
          </div>

          <ReadinessSidebar
            checklist={checklist}
            showDashboardCta={verified || kyc === 'rejected'}
            verified={verified}
            onGoDashboard={() => navigate('/app')}
          />
        </div>
      </div>
    </main>
  )
}
