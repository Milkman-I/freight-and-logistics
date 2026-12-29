/* ============================================================
   KYC steps — guided setup checklist card matching the new F&L style.
   ============================================================ */

import { SectionCard } from '../../../components/ui'

const KYC_STEPS = [
  {
    n: '01',
    title: 'Verify identity or company',
    body: 'A short automated identity check for individuals or businesses — usually reviewed in under a minute.',
  },
  {
    n: '02',
    title: 'Activate your settlement wallet',
    body: 'Connect your own EVM / Starknet wallet address to receive settlements.',
  },
  {
    n: '03',
    title: 'Open USD & EUR bank rails',
    body: 'Collect on ACH, Wire, and SEPA in your name — funds settle automatically to your wallet.',
  },
] as const

export function KycSteps() {
  return (
    <SectionCard title="How setup works">
      <div className="mt-5 space-y-3">
        {KYC_STEPS.map((s) => (
          <div key={s.n} className="flex gap-3.5 rounded-2xl border border-line bg-fog/60 p-4">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#163300] font-mono text-[11px] font-black tabular-nums text-[#9FE870] dark:bg-lime dark:text-on-lime">
              {s.n}
            </span>
            <div>
              <p className="text-sm font-bold text-ink">{s.title}</p>
              <p className="mt-0.5 text-xs leading-relaxed text-muted">{s.body}</p>
            </div>
          </div>
        ))}
      </div>
    </SectionCard>
  )
}
