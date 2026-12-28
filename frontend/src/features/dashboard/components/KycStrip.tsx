/* ============================================================
   KYC & onboarding status strip — straight off profiles + onboarding status.
   ============================================================ */

import { PillButton, StatusPill } from '../../../components/ui'
import type { KycStatus, TosStatus } from '../../../types/user'
import { statusTone } from '../../../utils/status'

const COPY: Record<KycStatus, { label: string; title: string; text: string; action: string | null }> = {
  approved: {
    label: 'Verified',
    title: 'Account verified',
    text: 'Your accounts are active and unlocked.',
    action: null,
  },
  under_review: {
    label: 'In review',
    title: 'Verification in progress',
    text: 'Your details are being reviewed. Receiving accounts unlock as soon as checks clear.',
    action: 'Check status',
  },
  incomplete: {
    label: 'Action needed',
    title: 'Finish your verification',
    text: 'A few details are still missing before your bank accounts can be unlocked.',
    action: 'Continue setup →',
  },
  rejected: {
    label: 'Unavailable',
    title: 'Verification could not be completed',
    text: 'Please contact support if you need help reviewing your submission.',
    action: null,
  },
  not_started: {
    label: 'Step 1 of 3',
    title: 'Verify your identity to get started',
    text: 'Complete a quick check to unlock USD, EUR, and global receiving bank details.',
    action: 'Start setup →',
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

  let title = s.title
  let message = s.text
  let ctaLabel = s.action

  if (needsTos) {
    title = 'Accept Terms of Service'
    message = 'Identity verified — agree to the terms to unlock wallets and bank accounts.'
    ctaLabel = 'Review & accept →'
  } else if (needsTasks) {
    title = `${openTasksCount} verification ${openTasksCount === 1 ? 'form needs' : 'forms need'} your attention`
    message = 'Complete the pending form to unlock your requested receiving bank account.'
    ctaLabel = 'Complete form →'
  } else if (needsAccounts) {
    title = 'Finish setting up your accounts'
    message = 'Verified — link a wallet to open your receiving bank accounts.'
    ctaLabel = 'Set up accounts →'
  }

  return (
    <div className="mt-6 flex flex-col items-start gap-4 rounded-[24px] border border-moss/25 bg-spring/40 px-5 py-4 sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill tone={kyc === 'not_started' ? 'lime' : statusTone(kyc)}>{s.label}</StatusPill>
          <p className="text-sm font-bold text-ink">{title}</p>
        </div>
        <p className="mt-1 text-xs leading-relaxed text-muted">{message}</p>
      </div>
      {ctaLabel && (
        <PillButton size="sm" onClick={onOpenKyc} className="w-full shrink-0 sm:w-auto">
          {ctaLabel}
        </PillButton>
      )}
    </div>
  )
}
