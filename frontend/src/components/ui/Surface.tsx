import type { ReactNode } from 'react'
import { StatusPill } from './Feedback'

export function SectionCard({
  id,
  title,
  subtitle,
  action,
  children,
  className = '',
}: {
  id?: string
  title?: string
  subtitle?: string
  action?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section
      id={id}
      className={`scroll-mt-28 rounded-[28px] border border-line bg-paper p-6 sm:p-7 ${className}`}
    >
      {(title || action) && (
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            {title && (
              <h2 className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-ink">
                <span className="h-2.5 w-2.5 shrink-0 rounded-full bg-ink" aria-hidden />
                {title}
              </h2>
            )}
            {subtitle && <p className="mt-1 pl-5 text-sm text-muted">{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function Kicker({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex rounded-full bg-spring px-3 py-1 text-[11px] font-bold uppercase tracking-[0.14em] text-moss dark:text-lime">
      {children}
    </span>
  )
}

export function BlockedAccountCard() {
  return (
    <section
      role="alert"
      className="mt-6 rounded-[28px] border border-[#E5484D]/40 bg-[#FDD9D7]/60 p-6 text-[#9B1C12] sm:p-7"
    >
      <div className="flex flex-wrap items-center gap-2.5">
        <StatusPill tone="bad">Account suspended</StatusPill>
        <h2 className="text-lg font-bold tracking-tight">Your account is currently blocked</h2>
      </div>
      <p className="mt-2 text-sm leading-relaxed">
        Access to wallets, bank accounts, and transfers has been suspended by an administrator.
        Please contact support if you believe this is a mistake.
      </p>
    </section>
  )
}

export function EmptyState({ text }: { text: string }) {
  return (
    <div className="mt-5 rounded-2xl border border-dashed border-line bg-fog/60 px-4 py-10 text-center text-sm text-muted">
      {text}
    </div>
  )
}
