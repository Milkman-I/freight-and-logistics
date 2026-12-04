/* ============================================================
   kyc/components/ReadinessSidebar — checklist + guided setup steps.
   ============================================================ */

import { PillButton, SectionCard } from '../../../components/ui'
import { KycSteps } from './KycSteps'

export function ReadinessSidebar({
  checklist,
  showDashboardCta,
  verified,
  onGoDashboard,
}: {
  checklist: { label: string; done: boolean }[]
  showDashboardCta: boolean
  verified: boolean
  onGoDashboard: () => void
}) {
  return (
    <aside className="space-y-6">
      <SectionCard title="Account Readiness">
        <ul className="mt-5 space-y-3.5">
          {checklist.map((item) => (
            <li key={item.label} className="flex items-center gap-3 text-sm">
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-black ${
                  item.done ? 'bg-[#163300] text-[#9FE870]' : 'border border-line bg-fog text-muted'
                }`}
              >
                {item.done ? '✓' : '·'}
              </span>
              <span className={item.done ? 'font-bold text-ink' : 'text-muted'}>{item.label}</span>
            </li>
          ))}
        </ul>

        {showDashboardCta && (
          <PillButton onClick={onGoDashboard} className="mt-6 w-full">
            Go to dashboard →
          </PillButton>
        )}
      </SectionCard>

      {!verified && <KycSteps />}
    </aside>
  )
}
