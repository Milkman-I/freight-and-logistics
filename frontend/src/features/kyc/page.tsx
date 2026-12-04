/*
  features/kyc — /kyc, OpenDue-inspired 2-column guided setup workspace for
  Individual KYC / Business KYB, Terms of Service, Compliance Tasks/RFIs,
  Wallets (MPC Vault + External), and Virtual Accounts.
*/

import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AppRail } from '../../components/AppRail'
import {
  FieldLabel,
  Kicker,
  type Notice,
  NoticeBanner,
  PillButton,
  SectionCard,
  Select,
  StatusPill,
  TextInput,
} from '../../components/ui'
import {
  ApiError,
  createOnboardingAccount,
  createVaultWallet,
  createVirtualAccount,
  getCategories,
  getComplianceTasks,
  getCountries,
  getKycLink,
  getOnboardingStatus,
  getRfiLink,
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
import { supabase } from '../../services/supabase'
import type {
  ComplianceTask,
  EndorsementSummary,
  MetaCategory,
  MetaCountry,
  OnboardingStatus,
  VirtualAccountRow,
  WalletRow,
} from '../../types/money'
import type { AccountType, UserProfile } from '../../types/user'
import { accountName } from '../../utils/accounts'
import { statusTone } from '../../utils/status'
import { KycSteps } from './components/KycSteps'

const KYC_LABEL: Record<UserProfile['kyc_status'], string> = {
  not_started: 'Not started',
  incomplete: 'Incomplete — finish your details',
  under_review: 'KYC pending review',
  approved: 'Verified',
  rejected: 'Verification failed',
}

const KNOWN_ENDORSEMENTS = [
  { code: 'usd_pr_bank_v1', label: 'USD Bank Rails (ACH / Wire)' },
  { code: 'eur_va_named_v1', label: 'Named EUR IBAN (SEPA)' },
] as const

type KycCache = {
  profile: UserProfile
  status: OnboardingStatus
  tasks: ComplianceTask[]
  endorsements: EndorsementSummary[]
  wallets: WalletRow[]
  accounts: VirtualAccountRow[]
}

const SYNC_COOLDOWN_MS = 5_000
const AUTO_SYNC_INTERVAL_MS = 20_000

export function KycPage() {
  const navigate = useNavigate()
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [status, setStatus] = useState<OnboardingStatus | null>(null)
  const [tasks, setTasks] = useState<ComplianceTask[]>([])
  const [endorsements, setEndorsements] = useState<EndorsementSummary[]>([])
  const [wallets, setWallets] = useState<WalletRow[]>([])
  const [accounts, setAccounts] = useState<VirtualAccountRow[]>([])
  const [loadFailed, setLoadFailed] = useState(false)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const [copiedWalletId, setCopiedWalletId] = useState<string | null>(null)

  // Stage 1: Onboarding account form
  const [accountType, setAccountType] = useState<AccountType>('individual')
  const [legalName, setLegalName] = useState('')
  const [country, setCountry] = useState('US')
  const [category, setCategory] = useState('')
  const [countries, setCountries] = useState<MetaCountry[]>(
    () => readCache<MetaCountry[]>('meta', 'countries') ?? [],
  )
  const [categories, setCategories] = useState<MetaCategory[]>(
    () => readCache<MetaCategory[]>('meta', 'categories:individual') ?? [],
  )
  const [hostedKycUrl, setHostedKycUrl] = useState<string | null>(null)

  // Stage 3: Wallet & VA setup
  const [showExternalForm, setShowExternalForm] = useState(false)
  const [extAddress, setExtAddress] = useState('')
  const [extFamily, setExtFamily] = useState<'evm' | 'starknet'>('evm')
  const [extPrimary, setExtPrimary] = useState(false)
  const [selectedWalletId, setSelectedWalletId] = useState('')

  const inFlightRef = useRef(false)
  const lastSyncRef = useRef(0)
  const hydratedRef = useRef(false)

  const applySnapshot = useCallback((snap: KycCache) => {
    setProfile(snap.profile)
    setStatus(snap.status)
    setLegalName((prev) => prev || snap.profile.full_name || '')
    setTasks(snap.tasks)
    setEndorsements(snap.endorsements)
    setWallets(snap.wallets)
    setAccounts(snap.accounts)
    if (snap.wallets.length > 0) {
      setSelectedWalletId((prev) => {
        if (prev && snap.wallets.some((w) => w.id === prev)) return prev
        return (snap.wallets.find((w) => w.is_primary) ?? snap.wallets[0]).id
      })
    }
  }, [])

  const load = useCallback(
    async (sync = true, force = false) => {
      const now = Date.now()
      if (inFlightRef.current) return
      if (!force && sync && now - lastSyncRef.current < SYNC_COOLDOWN_MS) return

      const {
        data: { session },
      } = await supabase.auth.getSession()
      const user = session?.user
      if (!user) {
        navigate('/login', { replace: true })
        return
      }

      const cached = readCache<KycCache>(user.id, 'kyc')
      if (cached && !hydratedRef.current) {
        hydratedRef.current = true
        applySnapshot(cached)
      }

      inFlightRef.current = true
      try {
        const [p, st] = await Promise.all([fetchProfile(user.id), getOnboardingStatus(sync)])
        let nextTasks: ComplianceTask[] = []
        let nextEndorsements: EndorsementSummary[] = []
        let nextWallets: WalletRow[] = []
        let nextAccounts: VirtualAccountRow[] = []

        if (st.due_account_id) {
          const comp = await getComplianceTasks(sync)
          nextTasks = comp.tasks
          nextEndorsements = comp.endorsements
        }

        if (st.kyc_status === 'approved' && st.tos_status === 'accepted') {
          const [ws, vas] = await Promise.all([listWallets(), listVirtualAccounts(sync)])
          nextWallets = ws
          nextAccounts = vas
        }

        const snapshot: KycCache = {
          profile: p,
          status: st,
          tasks: nextTasks,
          endorsements: nextEndorsements,
          wallets: nextWallets,
          accounts: nextAccounts,
        }
        applySnapshot(snapshot)
        hydratedRef.current = true
        writeCache(user.id, 'kyc', snapshot)
        setLoadFailed(false)
        lastSyncRef.current = Date.now()
      } catch {
        setLoadFailed(true)
      } finally {
        inFlightRef.current = false
      }
    },
    [navigate, applySnapshot],
  )

  useEffect(() => {
    let cancelled = false
    const bootstrap = async () => {
      const {
        data: { session },
      } = await supabase.auth.getSession()
      const uid = session?.user?.id
      const cached = uid ? readCache<KycCache>(uid, 'kyc') : null
      if (cached && !cancelled) {
        applySnapshot(cached)
      } else if (!cancelled) {
        await load(false, true)
      }
      if (!cancelled) {
        await load(true, !cached)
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
    return () => {
      cancelled = true
      window.removeEventListener('focus', onFocusOrVisible)
      document.removeEventListener('visibilitychange', onFocusOrVisible)
    }
  }, [load, applySnapshot])

  useEffect(() => {
    if (countries.length > 0) return
    void getCountries()
      .then((list) => {
        setCountries(list)
        writeCache('meta', 'countries', list)
      })
      .catch(() => null)
  }, [countries.length])

  useEffect(() => {
    const cacheKey = `categories:${accountType}`
    const cachedCats = readCache<MetaCategory[]>('meta', cacheKey)
    if (cachedCats && cachedCats.length > 0) {
      setCategories(cachedCats)
      setCategory((prev) => (cachedCats.some((c) => c.code === prev) ? prev : cachedCats[0].code))
      return
    }
    void getCategories(accountType)
      .then((list) => {
        setCategories(list)
        writeCache('meta', cacheKey, list)
        if (list.length > 0) {
          setCategory((prev) => (list.some((c) => c.code === prev) ? prev : list[0].code))
        }
      })
      .catch(() => null)
  }, [accountType])

  const kyc = status?.kyc_status ?? profile?.kyc_status ?? 'not_started'
  const tosAccepted = (status?.tos_status ?? profile?.tos_status) === 'accepted'
  const hasDueAccount = Boolean(status?.due_account_id ?? profile?.due_account_id)
  const kycApproved = kyc === 'approved'
  const verified = kycApproved && tosAccepted
  const hasVault = wallets.some((w) => w.kind === 'due_vault')
  const needsSetup = verified && accounts.length === 0

  useEffect(() => {
    if (!hasDueAccount || verified) return
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void load(true, false)
      }
    }, AUTO_SYNC_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [hasDueAccount, verified, load])

  async function handleStartOnboarding(e: React.FormEvent) {
    e.preventDefault()
    setNotice(null)
    if (!legalName.trim() || !country || !category) {
      setNotice({ kind: 'error', message: 'Please fill in your name, country, and category.' })
      return
    }
    setBusyAction('onboard')
    try {
      const res = await createOnboardingAccount({
        type: accountType,
        name: legalName.trim(),
        country,
        category,
        kyc_return_url: `${window.location.origin}/kyc`,
      })
      if (res.kyc_url) setHostedKycUrl(res.kyc_url)
      setNotice({
        kind: 'success',
        message: 'Account created — complete Terms of Service and identity check.',
      })
      await load(true, true)
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Failed to start onboarding.',
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleOpenTos() {
    setNotice(null)
    setBusyAction('tos')
    try {
      const res = await getTosLink(window.location.href)
      if (res.tos_url) window.open(res.tos_url, '_blank', 'noopener,noreferrer')
      else setNotice({ kind: 'error', message: 'Terms of Service URL is unavailable right now.' })
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not fetch Terms link.',
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleOpenKyc() {
    setNotice(null)
    setBusyAction('kyc')
    try {
      const res = await getKycLink(false)
      const url = res.kyc_url || hostedKycUrl
      if (url) {
        setHostedKycUrl(url)
        window.open(url, '_blank', 'noopener,noreferrer')
      } else {
        setNotice({ kind: 'error', message: 'Verification link is not ready yet.' })
      }
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not fetch verification link.',
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleOpenTask(t: ComplianceTask) {
    setNotice(null)
    setBusyAction(`task-${t.submission_id}`)
    try {
      const res = t.information_request_id
        ? await getRfiLink(t.information_request_id)
        : await getSubmissionLink(t.submission_id)
      window.open(res.url, '_blank', 'noopener,noreferrer')
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not open compliance task.',
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleSandboxApprove() {
    setNotice(null)
    setBusyAction('sandbox-approve')
    try {
      await sandboxApproveKyc()
      setNotice({ kind: 'success', message: 'Sandbox KYC approved — status synced.' })
      await load(true, true)
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Sandbox approval failed.',
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleProvisionVault() {
    setNotice(null)
    setBusyAction('vault')
    try {
      await createVaultWallet()
      setNotice({ kind: 'success', message: 'Due MPC Vault provisioned.' })
      await load(true, true)
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Failed to provision vault wallet.',
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleLinkExternal(e: React.FormEvent) {
    e.preventDefault()
    setNotice(null)
    if (!extAddress.trim()) {
      setNotice({ kind: 'error', message: 'Enter a valid wallet address.' })
      return
    }
    setBusyAction('ext-wallet')
    try {
      await linkExternalWallet({
        address: extAddress.trim(),
        network_family: extFamily,
        set_primary: extPrimary,
      })
      setExtAddress('')
      setShowExternalForm(false)
      setNotice({ kind: 'success', message: 'External wallet linked.' })
      await load(true, true)
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Failed to link wallet.',
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleRequestEndorsement(code: string) {
    setNotice(null)
    setBusyAction(`end-${code}`)
    try {
      const res = await requestEndorsement(code)
      setNotice({ kind: 'success', message: `Endorsement ${code}: ${res.status}` })
      if (res.open_submission_id) {
        const link = await getSubmissionLink(res.open_submission_id)
        window.open(link.url, '_blank', 'noopener,noreferrer')
      }
      await load(true, true)
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Endorsement request failed.',
      })
    } finally {
      setBusyAction(null)
    }
  }

  async function handleCreateVa(schemaIn: string, currencyIn: string, currencyOut: string) {
    setNotice(null)
    if (!selectedWalletId) {
      setNotice({ kind: 'error', message: 'Provision or link a wallet first.' })
      return
    }
    setBusyAction(`va-${schemaIn}`)
    try {
      await createVirtualAccount({
        wallet_id: selectedWalletId,
        schema_in: schemaIn,
        currency_in: currencyIn,
        currency_out: currencyOut,
      })
      setNotice({ kind: 'success', message: `${currencyIn} virtual account requested.` })
      await load(true, true)
    } catch (err) {
      if (err instanceof ApiError && err.code === 'endorsement_required') {
        const missing = (err.fields?.missing_endorsements as string[] | undefined) ?? []
        setNotice({
          kind: 'error',
          message: `Request required endorsement first: ${missing.join(', ') || err.message}`,
        })
      } else {
        setNotice({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Could not create virtual account.',
        })
      }
    } finally {
      setBusyAction(null)
    }
  }

  async function copyAddress(walletId: string, addr: string) {
    await navigator.clipboard.writeText(addr)
    setCopiedWalletId(walletId)
    window.setTimeout(() => setCopiedWalletId((cur) => (cur === walletId ? null : cur)), 1800)
  }

  const endorsementStatus = (code: string) =>
    endorsements.find((e) => e.code === code)?.status ?? 'not_requested'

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
        {/* Header + 3-Step Pill Stepper */}
        <div className="flex flex-col gap-6 border-b border-line pb-8 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-xl">
            <Kicker>Identity &amp; Account Setup</Kicker>
            {verified ? (
              <>
                <h1 className="mt-3 text-3xl font-black tracking-[-0.035em] text-ink sm:text-4xl">
                  Account verified &amp; ready ✓
                </h1>
                <p className="mt-2 text-sm leading-relaxed text-muted">
                  {needsSetup
                    ? 'Provision your MPC Vault or link an external wallet, then open USD or EUR bank rails.'
                    : 'All verification checks passed — manage your wallets and virtual bank accounts below.'}
                </p>
              </>
            ) : (
              <>
                <h1 className="mt-3 text-3xl font-black tracking-[-0.035em] text-ink sm:text-4xl">
                  Verify once, unlock global rails.
                </h1>
                <p className="mt-2 text-sm leading-relaxed text-muted">
                  Complete profile setup, Terms of Service, and Sumsub verification to unlock USD
                  &amp; EUR bank accounts.
                </p>
              </>
            )}
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <StatusPill tone={statusTone(kyc)}>{KYC_LABEL[kyc]}</StatusPill>
              {hasDueAccount && (
                <StatusPill tone={tosAccepted ? 'ok' : 'warn'}>
                  ToS: {tosAccepted ? 'Accepted' : 'Pending'}
                </StatusPill>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {stepperItems.map((step, i) => (
              <div key={step.n} className="flex items-center gap-2">
                <div
                  className={`flex items-center gap-2 rounded-full px-4 py-2 text-xs font-bold ${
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
              onClick={() => void load(true)}
              className="font-bold text-moss underline underline-offset-2 dark:text-lime"
            >
              Retry
            </button>
          </div>
        )}

        <NoticeBanner
          notice={notice}
          onDismiss={() => setNotice(null)}
          className="mt-6"
        />

        {/* 2-Column Workspace */}
        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_360px]">
          <div className="min-w-0 space-y-6">
            {/* Stage 1: No Due Account yet -> KYC / KYB Onboarding Form */}
            {!hasDueAccount && (
              <SectionCard
                title="Create verification profile"
                subtitle="Choose personal KYC or company KYB onboarding."
                action={
                  <div className="inline-flex rounded-full bg-[#163300] p-1">
                    {(['individual', 'business'] as const).map((t) => (
                      <button
                        key={t}
                        type="button"
                        onClick={() => setAccountType(t)}
                        className={`rounded-full px-4 py-1.5 text-[11px] font-bold uppercase tracking-[0.08em] transition-colors ${
                          accountType === t
                            ? 'bg-[#9FE870] text-[#163300]'
                            : 'text-[#E9F5DF] hover:text-[#9FE870]'
                        }`}
                      >
                        {t}
                      </button>
                    ))}
                  </div>
                }
              >
                <form onSubmit={handleStartOnboarding} className="mt-6 space-y-4">
                  <div>
                    <FieldLabel>
                      {accountType === 'business'
                        ? 'Registered legal business name'
                        : 'Full legal name'}
                    </FieldLabel>
                    <TextInput
                      value={legalName}
                      onChange={(e) => setLegalName(e.target.value)}
                      placeholder={accountType === 'business' ? 'Acme Freight LLC' : 'Jane Doe'}
                    />
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                      <FieldLabel>Country</FieldLabel>
                      <Select
                        value={country}
                        onChange={setCountry}
                        options={
                          countries.length > 0
                            ? countries.map((c) => ({
                                value: c.code,
                                label: `${c.name} (${c.code})`,
                              }))
                            : [
                                { value: 'US', label: 'United States (US)' },
                                { value: 'GB', label: 'United Kingdom (GB)' },
                                { value: 'DE', label: 'Germany (DE)' },
                              ]
                        }
                      />
                    </div>
                    <div>
                      <FieldLabel>Category</FieldLabel>
                      <Select
                        value={category}
                        onChange={setCategory}
                        options={
                          categories.length > 0
                            ? categories.map((c) => ({ value: c.code, label: c.name }))
                            : [{ value: 'employed', label: 'Employed' }]
                        }
                      />
                    </div>
                  </div>

                  <PillButton
                    type="submit"
                    disabled={busyAction !== null}
                    className="!mt-6 h-12 w-full"
                  >
                    {busyAction === 'onboard'
                      ? 'Creating profile…'
                      : `Start ${accountType === 'business' ? 'Business KYB' : 'Individual KYC'}`}
                  </PillButton>
                </form>
              </SectionCard>
            )}

            {/* Stage 2: Due Account Created -> Hosted ToS, KYC, Compliance Tasks */}
            {hasDueAccount && !verified && kyc !== 'rejected' && (
              <SectionCard
                title="Complete your verification steps"
                subtitle="Accept Terms of Service and complete Sumsub verification in a new tab — status refreshes automatically."
              >
                <div className="mt-6 flex flex-wrap gap-3">
                  {!tosAccepted && (
                    <PillButton
                      onClick={() => void handleOpenTos()}
                      disabled={busyAction !== null}
                    >
                      {busyAction === 'tos' ? 'Opening…' : 'Accept Terms of Service →'}
                    </PillButton>
                  )}
                  {!kycApproved && (
                    <PillButton
                      onClick={() => void handleOpenKyc()}
                      disabled={busyAction !== null}
                    >
                      {busyAction === 'kyc' ? 'Opening…' : 'Continue identity check →'}
                    </PillButton>
                  )}
                  {!kycApproved && (
                    <PillButton
                      variant="secondary"
                      onClick={() => void handleSandboxApprove()}
                      disabled={busyAction !== null}
                    >
                      {busyAction === 'sandbox-approve' ? 'Approving…' : 'Sandbox: Approve KYC'}
                    </PillButton>
                  )}
                </div>

                {tasks.length > 0 && (
                  <div className="mt-6 space-y-2.5 border-t border-line pt-5">
                    <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
                      Open compliance tasks
                    </p>
                    {tasks.map((t) => (
                      <div
                        key={t.submission_id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 p-4"
                      >
                        <div>
                          <p className="text-sm font-bold text-ink">
                            {t.preset_code || t.kind}
                            {t.is_video_id ? ' · Video verification' : ''}
                          </p>
                          <p className="text-xs text-muted">
                            Attempt #{t.attempt_number} · Status: {t.status}
                          </p>
                        </div>
                        <PillButton
                          size="sm"
                          onClick={() => void handleOpenTask(t)}
                          disabled={busyAction !== null}
                        >
                          Open task →
                        </PillButton>
                      </div>
                    ))}
                  </div>
                )}
              </SectionCard>
            )}

            {/* Stage 3: Verified -> Wallets, Endorsements & Virtual Accounts */}
            {verified && (
              <>
                <SectionCard
                  title="Settlement Wallets"
                  subtitle="Auto-sign 1-click payouts via Due MPC Vault or settle to your external EVM / Starknet address."
                  action={
                    <div className="flex flex-wrap gap-2">
                      {!hasVault && (
                        <PillButton
                          size="sm"
                          onClick={() => void handleProvisionVault()}
                          disabled={busyAction !== null}
                        >
                          {busyAction === 'vault' ? 'Provisioning…' : '+ Create MPC Vault'}
                        </PillButton>
                      )}
                      <PillButton
                        variant="secondary"
                        size="sm"
                        onClick={() => setShowExternalForm((s) => !s)}
                      >
                        {showExternalForm ? 'Cancel' : '+ Link external wallet'}
                      </PillButton>
                    </div>
                  }
                >
                  {showExternalForm && (
                    <form
                      onSubmit={handleLinkExternal}
                      className="mt-5 space-y-3 rounded-2xl border border-line bg-fog p-4"
                    >
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[170px_1fr]">
                        <Select
                          value={extFamily}
                          onChange={(v) => setExtFamily(v as 'evm' | 'starknet')}
                          options={[
                            { value: 'evm', label: 'Base / EVM' },
                            { value: 'starknet', label: 'Starknet' },
                          ]}
                        />
                        <TextInput
                          value={extAddress}
                          onChange={(e) => setExtAddress(e.target.value)}
                          placeholder="0x..."
                          className="bg-paper font-mono text-xs"
                        />
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <label className="flex items-center gap-2 text-xs font-semibold text-muted">
                          <input
                            type="checkbox"
                            checked={extPrimary}
                            onChange={(e) => setExtPrimary(e.target.checked)}
                          />
                          Set as primary wallet
                        </label>
                        <PillButton type="submit" size="sm" disabled={busyAction !== null}>
                          {busyAction === 'ext-wallet' ? 'Linking…' : 'Save external wallet'}
                        </PillButton>
                      </div>
                    </form>
                  )}

                  <div className="mt-5 space-y-2.5">
                    {wallets.length === 0 ? (
                      <p className="rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-sm text-muted">
                        No wallets yet — create an MPC Vault or link an external wallet above.
                      </p>
                    ) : (
                      wallets.map((w) => (
                        <div
                          key={w.id}
                          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 px-4 py-3.5"
                        >
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <p className="text-xs font-bold uppercase text-ink">
                                {w.kind === 'due_vault'
                                  ? 'Due MPC Vault'
                                  : `External (${w.network_family})`}
                              </p>
                              {w.is_primary && <StatusPill tone="ok">Primary</StatusPill>}
                            </div>
                            <p className="mt-0.5 truncate font-mono text-xs text-muted">
                              {w.address}
                            </p>
                          </div>
                          <button
                            type="button"
                            onClick={() => void copyAddress(w.id, w.address)}
                            className="rounded-full border border-line bg-paper px-3.5 py-1.5 text-[11px] font-bold text-ink transition-colors hover:bg-spring"
                          >
                            {copiedWalletId === w.id ? 'Copied' : 'Copy'}
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </SectionCard>

                <SectionCard
                  title="Rail Endorsements & Virtual Accounts"
                  subtitle="Ensure the USD or EUR endorsement is approved, then issue virtual bank details to any linked wallet."
                >
                  <div className="mt-5 space-y-2.5">
                    {KNOWN_ENDORSEMENTS.map((item) => {
                      const st = endorsementStatus(item.code)
                      return (
                        <div
                          key={item.code}
                          className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 px-4 py-3.5"
                        >
                          <div>
                            <p className="text-sm font-bold text-ink">{item.label}</p>
                            <p className="text-xs text-muted">
                              {item.code} · <span className="capitalize">{st.replace('_', ' ')}</span>
                            </p>
                          </div>
                          {st === 'approved' ? (
                            <StatusPill tone="ok">Approved</StatusPill>
                          ) : (
                            <PillButton
                              variant="secondary"
                              size="sm"
                              onClick={() => void handleRequestEndorsement(item.code)}
                              disabled={busyAction !== null}
                            >
                              {st === 'not_requested' ? 'Request' : 'Refresh'}
                            </PillButton>
                          )}
                        </div>
                      )
                    })}
                  </div>

                  {wallets.length > 0 && (
                    <div className="mt-6 space-y-4 border-t border-line pt-5">
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 sm:items-center">
                        <span className="text-xs font-bold text-ink">
                          Settle incoming deposits to
                        </span>
                        <Select
                          value={selectedWalletId}
                          onChange={setSelectedWalletId}
                          options={wallets.map((w) => ({
                            value: w.id,
                            label: `${w.kind === 'due_vault' ? 'MPC Vault' : w.network_family.toUpperCase()} (${w.address.slice(0, 8)}…)`,
                          }))}
                        />
                      </div>
                      <div className="flex flex-wrap gap-3">
                        <PillButton
                          onClick={() => void handleCreateVa('bank_us', 'USD', 'USDC')}
                          disabled={busyAction !== null}
                        >
                          {busyAction === 'va-bank_us'
                            ? 'Creating…'
                            : '+ Open US Checking (USD → USDC)'}
                        </PillButton>
                        <PillButton
                          variant="secondary"
                          onClick={() => void handleCreateVa('bank_sepa', 'EUR', 'EURC')}
                          disabled={busyAction !== null}
                        >
                          {busyAction === 'va-bank_sepa'
                            ? 'Creating…'
                            : '+ Open European IBAN (EUR → EURC)'}
                        </PillButton>
                      </div>
                    </div>
                  )}

                  {accounts.length > 0 && (
                    <div className="mt-5 space-y-2.5 border-t border-line pt-5">
                      {accounts.map((acc) => (
                        <div
                          key={acc.id}
                          className="flex items-center justify-between rounded-2xl border border-line bg-fog/50 px-4 py-3.5 text-xs"
                        >
                          <div>
                            <p className="font-bold text-ink">{accountName(acc)}</p>
                            <p className="text-muted">
                              Settles to {acc.currency_out} on {acc.rail_out}
                            </p>
                          </div>
                          <StatusPill tone={statusTone(acc.status)}>{acc.status}</StatusPill>
                        </div>
                      ))}
                    </div>
                  )}
                </SectionCard>
              </>
            )}
          </div>

          {/* Right Sidebar: Readiness Checklist + Guidance */}
          <aside className="space-y-6">
            <SectionCard title="Account Readiness">
              <ul className="mt-5 space-y-3.5">
                {checklist.map((item) => (
                  <li key={item.label} className="flex items-center gap-3 text-sm">
                    <span
                      className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-black ${
                        item.done
                          ? 'bg-[#163300] text-[#9FE870]'
                          : 'border border-line bg-fog text-muted'
                      }`}
                    >
                      {item.done ? '✓' : '·'}
                    </span>
                    <span className={item.done ? 'font-bold text-ink' : 'text-muted'}>
                      {item.label}
                    </span>
                  </li>
                ))}
              </ul>

              {(verified || kyc === 'rejected') && (
                <PillButton onClick={() => navigate('/app')} className="mt-6 w-full">
                  Go to dashboard →
                </PillButton>
              )}
            </SectionCard>

            {!verified && <KycSteps />}
          </aside>
        </div>
      </div>
    </main>
  )
}
