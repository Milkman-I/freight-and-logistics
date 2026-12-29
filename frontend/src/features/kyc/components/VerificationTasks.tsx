/* ============================================================
   kyc/components/VerificationTasks — Stage 2 ToS, KYC & RFI tasks.
   ============================================================ */

import { PillButton, SectionCard, StatusPill } from '../../../components/ui'
import type { ComplianceTask } from '../../../types/money'

const ENDORSEMENT_LABELS: Record<string, string> = {
  eur_va_named_v1: 'Named EUR IBAN (SEPA)',
  usd_pr_bank_v1: 'USD Bank Rails (ACH, Wire & SWIFT)',
  gbp_bank_v1: 'UK Bank Account (Faster Payments)',
  aed_bank_v1: 'UAE Bank Account (AED)',
  aud_bank_v1: 'Australian Bank Account (AUD)',
  brl_bank_v1: 'Brazil PIX (BRL)',
  chf_bank_v1: 'Swiss Bank Account (CHF)',
  mxn_bank_v1: 'Mexico Bank Account (SPEI)',
}

function formatCodeLabel(raw: string): string {
  return raw
    .replace(/_v\d+$/i, '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

function taskTitle(t: ComplianceTask): string {
  if (t.preset_code && ENDORSEMENT_LABELS[t.preset_code]) {
    return ENDORSEMENT_LABELS[t.preset_code]
  }
  if (t.preset_code) {
    return formatCodeLabel(t.preset_code)
  }
  return formatCodeLabel(t.kind || 'Verification check')
}

function taskKey(t: ComplianceTask): string {
  return t.submission_id ?? t.information_request_id ?? t.kind
}

export function VerificationTasks({
  tosAccepted,
  kycApproved,
  tasks,
  busyAction,
  showSandboxApprove,
  onOpenTos,
  onOpenKyc,
  onSandboxApprove,
  onOpenTask,
}: {
  tosAccepted: boolean
  kycApproved: boolean
  tasks: ComplianceTask[]
  busyAction: string | null
  showSandboxApprove: boolean
  onOpenTos: () => void
  onOpenKyc: () => void
  onSandboxApprove: () => void
  onOpenTask: (t: ComplianceTask) => void
}) {
  const baseDone = tosAccepted && kycApproved

  return (
    <SectionCard
      title={baseDone ? 'Additional verification needed' : 'Complete your verification steps'}
      subtitle={
        baseDone
          ? 'Finish the short form below in a new tab to unlock your requested bank account — status refreshes automatically.'
          : 'Follow these two quick steps in order. Each link opens in a new tab and your status updates automatically.'
      }
    >
      {(!tosAccepted || !kycApproved) && (
        <div className="mt-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 p-4">
            <div className="flex items-center gap-3">
              <span
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-black ${
                  tosAccepted
                    ? 'bg-[#163300] text-[#9FE870] dark:bg-lime dark:text-on-lime'
                    : 'border border-line bg-paper text-ink'
                }`}
              >
                {tosAccepted ? '✓' : '1'}
              </span>
              <div>
                <p className="text-sm font-bold text-ink">Accept Terms of Service</p>
                <p className="text-xs text-muted">
                  {tosAccepted
                    ? 'Completed — thank you.'
                    : 'Review and agree to the account terms.'}
                </p>
              </div>
            </div>
            {tosAccepted ? (
              <StatusPill tone="ok">Done</StatusPill>
            ) : (
              <PillButton size="sm" onClick={onOpenTos} disabled={busyAction !== null}>
                {busyAction === 'tos' ? 'Opening…' : 'Review & accept →'}
              </PillButton>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 p-4">
            <div className="flex items-center gap-3">
              <span
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-black ${
                  kycApproved
                    ? 'bg-[#163300] text-[#9FE870] dark:bg-lime dark:text-on-lime'
                    : 'border border-line bg-paper text-ink'
                }`}
              >
                {kycApproved ? '✓' : '2'}
              </span>
              <div>
                <p className="text-sm font-bold text-ink">Verify your identity</p>
                <p className="text-xs text-muted">
                  {kycApproved
                    ? 'Identity verified.'
                    : 'Takes about 2 minutes with a valid ID document.'}
                </p>
              </div>
            </div>
            {kycApproved ? (
              <StatusPill tone="ok">Verified</StatusPill>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <PillButton size="sm" onClick={onOpenKyc} disabled={busyAction !== null}>
                  {busyAction === 'kyc' ? 'Opening…' : 'Start identity check →'}
                </PillButton>
                {showSandboxApprove && (
                  <PillButton
                    variant="secondary"
                    size="sm"
                    onClick={onSandboxApprove}
                    disabled={busyAction !== null}
                  >
                    {busyAction === 'sandbox-approve' ? 'Approving…' : 'Sandbox: Approve KYC'}
                  </PillButton>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {tasks.length > 0 && (
        <div
          className={`space-y-2.5 ${!tosAccepted || !kycApproved ? 'mt-6 border-t border-line pt-5' : 'mt-5'}`}
        >
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
            Action required ({tasks.length})
          </p>
          {tasks.map((t) => {
            const key = taskKey(t)
            return (
              <div
                key={key}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 p-4"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-bold text-ink">{taskTitle(t)}</p>
                    {t.is_video_id && <StatusPill tone="neutral">Video ID check</StatusPill>}
                    <StatusPill tone={t.status === 'open' ? 'warn' : 'neutral'}>
                      {t.status === 'open' ? 'Form required' : t.status.replace(/_/g, ' ')}
                    </StatusPill>
                  </div>
                  <p className="mt-0.5 text-xs text-muted">
                    Complete this quick form in a new tab, then return here — status updates
                    automatically.
                  </p>
                </div>
                <PillButton size="sm" onClick={() => onOpenTask(t)} disabled={busyAction !== null}>
                  {busyAction === `task-${key}` ? 'Opening…' : 'Complete form →'}
                </PillButton>
              </div>
            )
          })}
        </div>
      )}
    </SectionCard>
  )
}
