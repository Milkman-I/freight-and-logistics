import type { ReactNode } from 'react'
import type { Tone } from '../../utils/status'

const TONE_CLS: Record<Tone, string> = {
  ok: 'bg-[#D6F5C0] text-[#2E5B12] dark:border dark:border-[#9FE870]/30 dark:bg-[#9FE870]/15 dark:text-[#9FE870]',
  warn: 'bg-[#FFE9B8] text-[#8A5A00] dark:border dark:border-amber-400/30 dark:bg-amber-400/15 dark:text-amber-200',
  bad: 'bg-[#FDD9D7] text-[#9B1C12] dark:border dark:border-rose-400/30 dark:bg-rose-400/15 dark:text-rose-200',
  neutral: 'border border-line bg-fog text-muted',
  lime: 'bg-lime text-on-lime',
}

export function StatusPill({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-bold capitalize ${TONE_CLS[tone]}`}
    >
      {children}
    </span>
  )
}

export type Notice = { kind: 'error' | 'success' | 'info'; message: string }

const NOTICE_CLS: Record<Notice['kind'], string> = {
  error: 'border-[#E5484D]/40 bg-[#FDD9D7]/70 text-[#9B1C12]',
  success: 'border-[#5B8A1E]/40 bg-[#D6F5C0]/70 text-[#2E5B12]',
  info: 'border-line bg-fog text-ink',
}

export function NoticeBanner({
  notice,
  onDismiss,
  className = '',
}: {
  notice: Notice | null
  onDismiss?: () => void
  className?: string
}) {
  if (!notice) return null
  return (
    <div
      role={notice.kind === 'error' ? 'alert' : 'status'}
      className={`flex items-start justify-between gap-3 rounded-2xl border px-4 py-3 text-sm font-medium ${NOTICE_CLS[notice.kind]} ${className}`}
    >
      <span>{notice.message}</span>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss message"
          className="shrink-0 text-xs font-bold opacity-70 transition-opacity hover:opacity-100"
        >
          ✕
        </button>
      )}
    </div>
  )
}

export function LivePill({ syncing }: { syncing: boolean }) {
  return (
    <span
      className="inline-flex h-10 items-center gap-2 rounded-full border border-line bg-fog px-3.5 text-[11px] font-bold uppercase tracking-[0.08em] text-muted"
      aria-live="polite"
    >
      <span className="relative flex h-2.5 w-2.5 shrink-0 items-center justify-center" aria-hidden>
        <span
          className={`absolute inline-flex h-full w-full rounded-full bg-[#5B8A1E] opacity-75 dark:bg-lime ${
            syncing ? 'animate-ping' : 'animate-ping [animation-duration:2s]'
          } motion-reduce:animate-none`}
        />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-[#5B8A1E] dark:bg-lime" />
      </span>
      {syncing ? 'Auto-syncing' : 'Live'}
    </span>
  )
}
