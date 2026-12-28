/* ============================================================
   F&L UI primitives — ConfirmDialog (src/components/ui/ConfirmDialog.tsx)
   ============================================================ */

import { type ReactNode, useEffect, useId } from 'react'
import { PillButton } from './Button'

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  tone = 'default',
  busy = false,
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  description: ReactNode
  confirmLabel?: string
  cancelLabel?: string
  tone?: 'default' | 'danger'
  busy?: boolean
  onConfirm: () => void
  onCancel: () => void
}) {
  const titleId = useId()
  useEffect(() => {
    if (!open) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !busy) {
        onCancel()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, busy, onCancel])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-[#0B1A04]/70 p-4 backdrop-blur-sm"
      onClick={() => {
        if (!busy) onCancel()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(e) => e.stopPropagation()}
        className="dialog-in w-full max-w-md rounded-[28px] border border-line bg-paper p-6 shadow-[0_24px_64px_rgba(0,0,0,0.45)]"
      >
        <h3 id={titleId} className="text-lg font-black tracking-tight text-ink">
          {title}
        </h3>
        <div className="mt-2.5 text-sm leading-relaxed text-muted">{description}</div>
        <div className="mt-6 flex flex-wrap justify-end gap-2.5">
          <PillButton variant="secondary" size="sm" onClick={onCancel} disabled={busy}>
            {cancelLabel}
          </PillButton>
          {tone === 'danger' ? (
            <button
              type="button"
              onClick={onConfirm}
              disabled={busy}
              className="inline-flex h-9 items-center justify-center rounded-full bg-danger px-4 text-xs font-extrabold tracking-[0.01em] text-white transition-opacity hover:opacity-90 disabled:pointer-events-none disabled:opacity-50"
            >
              {busy ? 'Working…' : confirmLabel}
            </button>
          ) : (
            <PillButton size="sm" onClick={onConfirm} disabled={busy}>
              {busy ? 'Working…' : confirmLabel}
            </PillButton>
          )}
        </div>
      </div>
    </div>
  )
}
