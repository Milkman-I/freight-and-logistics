/* ============================================================
   KYC & onboarding status strip — straight off profiles + onboarding status.
   ============================================================ */

import { PillButton, StatusPill } from '../../../components/ui'
import type { KycStatus, TosStatus } from '../../../types/user'
import { statusTone } from '../../../utils/status'

const COPY: Record<KycStatus, { label: string; text: string; action: string | null }> = {
  approved: {
    label: 'Verified',
    text: 'Verified — your accounts are active and unlocked.',
    action: null,
  },
  under_review: {
    label: 'KYC pending review',
    text: 'KYC in review. Money features unlock as soon as checks clear.',
    action: 'Check status',
  },
  incomplete: {
    label: 'Incomplete',
    text: 'Your verification isn’t finished yet.',
    action: 'Finish verification',
  },
  rejected: {
    label: 'Verification failed',
    text: 'Verification failed. Contact support to retry.',
    action: null,
  },
  not_started: {
    label: 'Action needed',
    text: 'One quick check and your USD & EUR bank details go live.',
    action: 'Verify identity →',
  },
}

export function KycStrip({
  kyc,
  tosStatus = 'pending',
  openTasksCount = 0,
  accountsReady = true,
  onOpenKyc,
}: {
  kyc: KycStatus
  tosStatus?: TosStatus
  openTasksCount?: number
  accountsReady?: boolean
  onOpenKyc: () => void
}) {
  const s = COPY[kyc]
  const needsTos = kyc === 'approved' && tosStatus !== 'accepted'
  const needsTasks = openTasksCount > 0
  const needsAccounts = kyc === 'approved' && !needsTos && !accountsReady

  if (kyc === 'approved' && !needsTos && !needsTasks && !needsAccounts) {
    return null
  }

  let message = s.text
  let ctaLabel = s.action

  if (needsTos) {
    message = 'Identity verified — accept Terms of Service to unlock wallets and bank accounts.'
    ctaLabel = 'Accept ToS →'
  } else if (needsTasks) {
    message = `${openTasksCount} compliance ${openTasksCount === 1 ? 'task needs' : 'tasks need'} your attention.`
    ctaLabel = 'Complete task →'
  } else if (needsAccounts) {
    message = 'Verified — create your MPC Vault or link a wallet to open bank details.'
    ctaLabel = 'Set up accounts'
  }

  return (
    <div className="mt-6 flex flex-col items-start gap-3 rounded-[24px] border border-line bg-fog px-5 py-4 sm:flex-row sm:items-center">
      <StatusPill tone={kyc === 'not_started' ? 'lime' : statusTone(kyc)}>{s.label}</StatusPill>
      <p className="min-w-0 flex-1 text-sm font-medium leading-snug text-ink">{message}</p>
      {ctaLabel && (
        <PillButton size="sm" onClick={onOpenKyc} className="w-full shrink-0 sm:w-auto">
          {ctaLabel}
        </PillButton>
      )}
    </div>
  )
}
