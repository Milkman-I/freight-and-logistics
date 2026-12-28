/* ============================================================
   useKycWorkspace — state, cache hydration, auto-sync, return-tab
   refresh, and onboarding/verification/rail actions for KycPage.
   ============================================================ */

import { useCallback, useEffect, useRef, useState } from 'react'
import type { Notice } from '../../components/ui'
import { useAutoSync } from '../../hooks/useAutoSync'
import {
  ApiError,
  createOnboardingAccount,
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
import { isBlockedProfile, isEndorsementPending } from '../../utils/status'
import { openExternalUrl } from '../../utils/url'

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

export function useKycWorkspace(userId: string) {
  const [initialCache] = useState(() => readCache<KycCache>(userId, 'kyc'))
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
  const availableRailsRef = useRef<AvailableBankChannel[]>(initialCache?.availableRails ?? [])

  const applySnapshot = useCallback((snap: KycCache) => {
    setProfile(snap.profile)
    setStatus(snap.status)
    if (snap.runtimeConfig) setRuntimeConfig(snap.runtimeConfig)
    setTasks(snap.tasks)
    setEndorsements(snap.endorsements)
    setWallets(snap.wallets)
    setAccounts(snap.accounts)
    const nextRails = snap.availableRails ?? []
    availableRailsRef.current = nextRails
    setAvailableRails(nextRails)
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
      if (!hydratedRef.current) {
        const cached = readCache<KycCache>(userId, 'kyc')
        if (cached) {
          hydratedRef.current = true
          applySnapshot(cached)
        }
      }

      try {
        const p = await fetchProfile(userId)
        if (isBlockedProfile(p)) {
          setProfile(p)
          setLoadFailed(false)
          return
        }
        const [st, cfg] = await Promise.all([
          getOnboardingStatus(sync),
          getRuntimeConfig(),
        ])
        const comp = st.due_account_id
          ? await getComplianceTasks(sync)
          : { tasks: [], endorsements: [] }

        const isReady = st.kyc_status === 'approved' && st.tos_status === 'accepted'
        const [nextWallets, nextAccounts, nextRails] = isReady
          ? await Promise.all([
              listWallets(sync),
              listVirtualAccounts(sync),
              getAvailableBankChannels(
                st.account_type ?? p?.account_type,
                false,
                cfg.default_settlement_currency,
              ).catch(() => null),
            ])
          : [[], [], []]

        const resolvedRails = nextRails ?? availableRailsRef.current
        const snapshot: KycCache = {
          profile: p,
          status: st,
          runtimeConfig: cfg,
          tasks: comp.tasks,
          endorsements: comp.endorsements,
          wallets: nextWallets,
          accounts: nextAccounts,
          availableRails: resolvedRails,
        }
        applySnapshot(snapshot)
        hydratedRef.current = true
        writeCache(userId, 'kyc', snapshot)
        setLoadFailed(false)
      } catch {
        setLoadFailed(true)
      } finally {
        setLoading(false)
      }
    },
    [userId, applySnapshot],
  )

  const isBlocked = isBlockedProfile(profile)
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

  async function runEndorsementLinkFlow(options: {
    code: string
    submissionMessage: string
    approvedMessage: string
    requestedMessage: string
    onApproved?: () => Promise<void>
  }) {
    const res = await requestEndorsement(options.code)
    if (res.open_submission_id) {
      const link = await getSubmissionLink(res.open_submission_id)
      if (openExternalUrl(link.url)) {
        awaitingReturnRef.current = true
        setNotice({ kind: 'info', message: options.submissionMessage })
      } else {
        setNotice({
          kind: 'error',
          message: 'Verification link could not be opened — allow popups and try again.',
        })
      }
      await reload(true, true)
      return
    }
    if (res.status === 'approved') {
      if (options.onApproved) {
        await options.onApproved()
      }
      setNotice({ kind: 'success', message: options.approvedMessage })
      await reload(true, true)
      return
    }
    setNotice({ kind: 'success', message: options.requestedMessage })
    await reload(true, true)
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
    const taskKey = t.submission_id ?? t.information_request_id ?? ''
    await runAction(
      `task-${taskKey}`,
      async () => {
        try {
          const res =
            (t.is_video_id || !t.information_request_id) && t.submission_id
              ? await getSubmissionLink(t.submission_id)
              : t.information_request_id
                ? await getRfiLink(t.information_request_id)
                : null
          if (!res) {
            setNotice({ kind: 'error', message: 'Compliance task link is not available.' })
            return
          }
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
    setNotice(null)
    setBusyAction(`endorsement-${code}`)
    try {
      await runEndorsementLinkFlow({
        code,
        submissionMessage: `Complete the short ${rail.currency_in} named-account verification in the new tab — status updates automatically.`,
        approvedMessage: `Named ${meta.shortTitle} unlocked — click + Open to create your named account.`,
        requestedMessage: `Named ${meta.shortTitle} requested — status will update automatically once approved.`,
      })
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
    const meta = bankRailInfo(rail.schema_in, rail.currency_in, rail.currency_out)
    const missingCode = rail.endorsements_required.find(
      (code) => !endorsements.some((e) => e.code === code && e.status === 'approved'),
    )
    if (missingCode) {
      setBusyAction(`rail-${rail.schema_in}-${rail.currency_in}`)
      try {
        await runEndorsementLinkFlow({
          code: missingCode,
          submissionMessage: `Complete the short ${rail.currency_in} verification step in the new tab — status updates automatically.`,
          onApproved: async () => {
            if (selectedWalletId) {
              await createVirtualAccount({
                wallet_id: selectedWalletId,
                schema_in: rail.schema_in,
                currency_in: rail.currency_in,
                currency_out: rail.currency_out,
              })
            }
          },
          approvedMessage: selectedWalletId
            ? `${meta.title} opened.`
            : `${meta.title} verified — link a settlement wallet above to open your account.`,
          requestedMessage: `${meta.title} access requested — your account will unlock automatically once approved.`,
        })
      } catch (reqErr) {
        setNotice({
          kind: 'error',
          message:
            reqErr instanceof Error ? reqErr.message : `Could not request ${meta.title} access.`,
        })
      } finally {
        setBusyAction(null)
      }
      return
    }
    if (!selectedWalletId) {
      setNotice({ kind: 'error', message: 'Link a settlement wallet above first.' })
      return
    }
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
          await runEndorsementLinkFlow({
            code: missing[0],
            submissionMessage: `Complete the short ${rail.currency_in} verification step in the new tab — status updates automatically.`,
            onApproved: async () => {
              await createVirtualAccount({
                wallet_id: selectedWalletId,
                schema_in: rail.schema_in,
                currency_in: rail.currency_in,
                currency_out: rail.currency_out,
              })
            },
            approvedMessage: `${meta.title} opened.`,
            requestedMessage: `${meta.title} access requested — your account will unlock automatically once approved.`,
          })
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

  return {
    profile,
    status,
    runtimeConfig,
    tasks,
    endorsements,
    wallets,
    accounts,
    availableRails,
    selectedWalletId,
    setSelectedWalletId,
    loading,
    loadFailed,
    busyAction,
    notice,
    setNotice,
    reload,
    isBlocked,
    kyc,
    tosAccepted,
    hasDueAccount,
    kycApproved,
    verified,
    stepperItems,
    checklist,
    handleStartOnboarding,
    handleOpenTos,
    handleOpenKyc,
    handleOpenTask,
    handleSandboxApprove,
    handleLinkExternal,
    handleRequestOptionalEndorsement,
    handleOpenBankAccount,
  }
}
