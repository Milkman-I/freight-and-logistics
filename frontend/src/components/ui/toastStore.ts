import { useEffect, useRef } from 'react'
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

export type ToastListener = (items: ToastItem[]) => void

const MAX_TOASTS = 4
let nextId = 1
let items: ToastItem[] = []
const listeners = new Set<ToastListener>()

function emit(): void {
  for (const listener of listeners) {
    listener(items)
  }
}

export function getToastItems(): ToastItem[] {
  return items
}

export function subscribeToasts(listener: ToastListener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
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
