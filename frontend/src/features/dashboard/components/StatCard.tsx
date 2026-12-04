/* ============================================================
   Stat card — crisp OpenDue-style metric tile for the dashboard.
   ============================================================ */

import type { ReactNode } from 'react'

export function StatCard({
  icon,
  title,
  value,
  sub,
}: {
  icon: ReactNode
  title: string
  value: string
  sub: string
}) {
  return (
    <div className="flex flex-col justify-between rounded-[28px] border border-line bg-fog p-6 transition-transform duration-200 hover:-translate-y-0.5">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">{title}</p>
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line bg-paper text-moss dark:text-lime">
          {icon}
        </span>
      </div>
      <div className="mt-6">
        <p className="font-mono text-2xl font-extrabold tracking-tight text-ink tabular-nums sm:text-3xl">
          {value}
        </p>
        <p className="mt-1 text-xs text-muted">{sub}</p>
      </div>
    </div>
  )
}
