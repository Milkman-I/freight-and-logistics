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
}

function taskTitle(t: ComplianceTask): string {
  if (t.preset_code && ENDORSEMENT_LABELS[t.preset_code]) {
    return ENDORSEMENT_LABELS[t.preset_code]
  }
  return t.preset_code || t.kind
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
      title={baseDone ? 'Bank rail verifications' : 'Complete your verification steps'}
      subtitle={
        baseDone
          ? 'Finish the short verification form for each requested bank rail in a new tab — status refreshes automatically.'
          : 'Accept Terms of Service and complete Sumsub verification in a new tab — status refreshes automatically.'
      }
    >
      {(!tosAccepted || !kycApproved) && (
        <div className="mt-6 flex flex-wrap gap-3">
          {!tosAccepted && (
            <PillButton onClick={onOpenTos} disabled={busyAction !== null}>
              {busyAction === 'tos' ? 'Opening…' : 'Accept Terms of Service →'}
            </PillButton>
          )}
          {!kycApproved && (
            <PillButton onClick={onOpenKyc} disabled={busyAction !== null}>
              {busyAction === 'kyc' ? 'Opening…' : 'Continue identity check →'}
            </PillButton>
          )}
          {!kycApproved && showSandboxApprove && (
            <PillButton
              variant="secondary"
              onClick={onSandboxApprove}
              disabled={busyAction !== null}
            >
              {busyAction === 'sandbox-approve' ? 'Approving…' : 'Sandbox: Approve KYC'}
            </PillButton>
          )}
        </div>
      )}

      {tasks.length > 0 && (
        <div
          className={`space-y-2.5 ${!tosAccepted || !kycApproved ? 'mt-6 border-t border-line pt-5' : 'mt-5'}`}
        >
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">
            Open compliance tasks
          </p>
          {tasks.map((t) => (
            <div
              key={t.submission_id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 p-4"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-bold text-ink">
                    {taskTitle(t)}
                    {t.is_video_id ? ' · Video verification' : ''}
                  </p>
                  <StatusPill tone={t.status === 'open' ? 'warn' : 'neutral'}>
                    {t.status === 'open' ? 'Form required' : t.status.replace(/_/g, ' ')}
                  </StatusPill>
                </div>
                <p className="mt-0.5 text-xs text-muted">
                  Attempt #{t.attempt_number}
                  {t.preset_code ? ` · ${t.preset_code}` : ''}
                </p>
              </div>
              <PillButton size="sm" onClick={() => onOpenTask(t)} disabled={busyAction !== null}>
                {busyAction === `task-${t.submission_id}` ? 'Opening…' : 'Open form →'}
              </PillButton>
            </div>
          ))}
        </div>
      )}
    </SectionCard>
  )
}
