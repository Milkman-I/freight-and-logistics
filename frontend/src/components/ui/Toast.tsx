/* ============================================================
   F&L UI primitives — Toast notification system (src/components/ui/Toast.tsx)
   Lightweight floating notification stack using popover="manual",
   ariaNotify() with live-region fallback, and hover/focus pause.
   ============================================================ */

import { useEffect, useRef, useState } from 'react'
import { Icon, ICONS } from '../icons'
import type { Notice } from './Feedback'

export type ToastKind = 'success' | 'error' | 'warning' | 'info'

export type ToastItem = {
  id: string
  kind: ToastKind
  title?: string
  message: string
  durationMs: number
}

type ToastInput = {
  kind: ToastKind
  title?: string
  message: string
  durationMs?: number
}

type ToastListener = (items: ToastItem[]) => void

const MAX_TOASTS = 4
let nextId = 1
let items: ToastItem[] = []
const listeners = new Set<ToastListener>()

function emit(): void {
  for (const listener of listeners) {
    listener(items)
  }
}

export function pushToast({ kind, title, message, durationMs }: ToastInput): string {
  const existing = items.find((t) => t.kind === kind && t.message === message && t.title === title)
  if (existing) return existing.id

  const id = `toast-${nextId++}`
  const resolvedDuration = durationMs ?? (kind === 'error' ? 6000 : 4500)
  items = [...items, { id, kind, title, message, durationMs: resolvedDuration }].slice(-MAX_TOASTS)
  emit()
  return id
}

export function dismissToast(id: string): void {
  const next = items.filter((t) => t.id !== id)
  if (next.length === items.length) return
  items = next
  emit()
}

export const toast = {
  success: (message: string, title?: string) => pushToast({ kind: 'success', message, title }),
  error: (message: string, title?: string) => pushToast({ kind: 'error', message, title }),
  warning: (message: string, title?: string) => pushToast({ kind: 'warning', message, title }),
  info: (message: string, title?: string) => pushToast({ kind: 'info', message, title }),
}

export function useNoticeToast(notice: Notice | null, onConsumed: () => void): void {
  const consumedRef = useRef(onConsumed)
  useEffect(() => {
    consumedRef.current = onConsumed
  })

  useEffect(() => {
    if (!notice) return
    pushToast({ kind: notice.kind, message: notice.message })
    consumedRef.current()
  }, [notice])
}

const KIND_STYLE: Record<ToastKind, { border: string; dot: string; label: string }> = {
  success: {
    border: 'border-moss/40 dark:border-lime/35',
    dot: 'bg-[#5B8A1E] text-white dark:bg-[#9FE870] dark:text-[#163300]',
    label: 'Success',
  },
  error: {
    border: 'border-danger/45',
    dot: 'bg-danger text-white',
    label: 'Error',
  },
  warning: {
    border: 'border-warning/45',
    dot: 'bg-warning text-[#163300]',
    label: 'Notice',
  },
  info: {
    border: 'border-line',
    dot: 'bg-[#163300] text-[#9FE870] dark:bg-spring dark:text-ink',
    label: 'Info',
  },
}

function ToastCard({ item }: { item: ToastItem }) {
  const [paused, setPaused] = useState(false)
  const style = KIND_STYLE[item.kind]

  useEffect(() => {
    if (paused || item.durationMs <= 0) return
    const timer = window.setTimeout(() => dismissToast(item.id), item.durationMs)
    return () => window.clearTimeout(timer)
  }, [item.id, item.durationMs, paused])

  return (
    <div
      role={item.kind === 'error' ? 'alert' : 'status'}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className={`toast-in pointer-events-auto flex w-full items-start gap-3 rounded-2xl border bg-paper px-4 py-3.5 shadow-[0_18px_40px_rgba(12,26,4,0.22)] dark:shadow-[0_18px_48px_rgba(0,0,0,0.5)] ${style.border}`}
    >
      <span
        aria-hidden
        className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-black ${style.dot}`}
      >
        {item.kind === 'success' ? (
          <Icon d={ICONS.check} strokeWidth={2.8} className="h-3 w-3" />
        ) : item.kind === 'error' ? (
          '!'
        ) : item.kind === 'warning' ? (
          '!'
        ) : (
          'i'
        )}
      </span>
      <div className="min-w-0 flex-1">
        {item.title && <p className="text-xs font-extrabold text-ink">{item.title}</p>}
        <p className={`${item.title ? 'mt-0.5' : ''} text-xs font-medium leading-relaxed text-ink`}>
          {item.message}
        </p>
      </div>
      <button
        type="button"
        onClick={() => dismissToast(item.id)}
        aria-label="Dismiss notification"
        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-muted transition-colors hover:bg-fog hover:text-ink"
      >
        <Icon d={ICONS.close} strokeWidth={2.2} className="h-3 w-3" />
      </button>
    </div>
  )
}

export function ToastViewport() {
  const [list, setList] = useState<ToastItem[]>(() => items)
  const [announcement, setAnnouncement] = useState('')
  const containerRef = useRef<HTMLDivElement>(null)
  const prevIdsRef = useRef<Set<string>>(new Set())

  useEffect(() => {
    const listener: ToastListener = (next) => {
      setList(next)
      const latest = next.find((t) => !prevIdsRef.current.has(t.id))
      prevIdsRef.current = new Set(next.map((t) => t.id))
      if (!latest) return
      const text = latest.title ? `${latest.title}: ${latest.message}` : latest.message
      const nav = document as Document & {
        ariaNotify?: (message: string, opts?: { priority?: 'normal' | 'high' }) => void
      }
      if (typeof nav.ariaNotify === 'function') {
        nav.ariaNotify(text, { priority: latest.kind === 'error' ? 'high' : 'normal' })
      } else {
        setAnnouncement(text)
      }
    }
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  }, [])

  useEffect(() => {
    const el = containerRef.current as (HTMLDivElement & {
      showPopover?: () => void
      hidePopover?: () => void
    }) | null
    if (!el || typeof el.showPopover !== 'function' || typeof el.hidePopover !== 'function') return
    try {
      if (list.length > 0 && !el.matches(':popover-open')) {
        el.showPopover()
      } else if (list.length === 0 && el.matches(':popover-open')) {
        el.hidePopover()
      }
    } catch {
      // Ignore top-layer state errors on unsupported/transitioning browsers
    }
  }, [list.length])

  const popoverProps =
    typeof HTMLElement !== 'undefined' && 'popover' in HTMLElement.prototype
      ? ({ popover: 'manual' } as Record<string, string>)
      : {}

  return (
    <>
      <div aria-live="polite" aria-atomic="true" className="sr-only">
        {announcement}
      </div>
      <div
        ref={containerRef}
        role="region"
        aria-label="Notifications"
        {...popoverProps}
        className="pointer-events-none fixed inset-x-4 top-4 z-[80] m-0 flex max-w-none flex-col gap-2.5 border-0 bg-transparent p-0 sm:inset-x-auto sm:bottom-5 sm:right-5 sm:top-auto sm:w-[360px]"
      >
        {list.map((item) => (
          <ToastCard key={item.id} item={item} />
        ))}
      </div>
    </>
  )
}
