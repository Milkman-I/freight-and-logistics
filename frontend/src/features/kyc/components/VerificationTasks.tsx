/* ============================================================
   kyc/components/VerificationTasks — Stage 2 ToS, KYC & RFI tasks.
   ============================================================ */

import { PillButton, SectionCard } from '../../../components/ui'
import type { ComplianceTask } from '../../../types/money'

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
  return (
    <SectionCard
      title="Complete your verification steps"
      subtitle="Accept Terms of Service and complete Sumsub verification in a new tab — status refreshes automatically."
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
                <p className="text-sm font-bold text-ink">
                  {t.preset_code || t.kind}
                  {t.is_video_id ? ' · Video verification' : ''}
                </p>
                <p className="text-xs text-muted">
                  Attempt #{t.attempt_number} · Status: {t.status}
                </p>
              </div>
              <PillButton size="sm" onClick={() => onOpenTask(t)} disabled={busyAction !== null}>
                Open task →
              </PillButton>
            </div>
          ))}
        </div>
      )}
    </SectionCard>
  )
}
