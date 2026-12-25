/* ============================================================
   TransferRowItem — shared transfer table row for Dashboard History & ActivityPage.
   ============================================================ */

import { useEffect, useRef, useState } from 'react'
import { Icon, ICONS } from '../../../components/icons'
import { StatusPill } from '../../../components/ui'
import type { TransferRow } from '../../../types/money'
import { fmtDate, money } from '../../../utils/format'
import { statusTone } from '../../../utils/status'
import { canShowFundingInstructions } from './TransferInstructionsModal'

export function TransferRowItem({
  transfer: t,
  showDateColumn = false,
  onClick,
  onViewInstructions,
}: {
  transfer: TransferRow
  showDateColumn?: boolean
  onClick?: () => void
  onViewInstructions?: (transfer: TransferRow) => void
}) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)
  const showMenu = Boolean(onViewInstructions && canShowFundingInstructions(t))

  useEffect(() => {
    if (!menuOpen) return
    const onOutsideClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', onOutsideClick)
    return () => document.removeEventListener('mousedown', onOutsideClick)
  }, [menuOpen])

  return (
    <tr
      onClick={onClick}
      className={
        onClick
          ? 'cursor-pointer border-b border-line/60 transition-colors hover:bg-fog/50'
          : 'border-b border-line/60 last:border-0'
      }
    >
      <td className="py-4 pr-4">
        <div className="flex items-center gap-3">
          <span
            className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border ${
              t.direction === 'in'
                ? 'border-lime/60 bg-spring text-moss dark:text-lime'
                : 'border-line bg-fog text-muted'
            }`}
          >
            <Icon d={t.direction === 'in' ? ICONS.inArrow : ICONS.outArrow} className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <p className="truncate font-bold text-ink">
              {t.description || (t.direction === 'in' ? 'Incoming deposit' : 'Outgoing transfer')}
            </p>
            {showDateColumn ? (
              <p className="truncate text-xs text-muted">
                {t.counterparty || t.category || 'Transfer'}
              </p>
            ) : (
              <p className="text-xs text-muted">
                {fmtDate(t.created_at)}
                {t.counterparty ? ` · ${t.counterparty}` : ''}
              </p>
            )}
          </div>
        </div>
      </td>
      <td className="py-4 pr-4 font-mono text-xs font-bold uppercase text-muted">
        {t.rail ?? '—'}
      </td>
      <td className="py-4 pr-4">
        <StatusPill tone={statusTone(t.status)}>{t.status.replace(/_/g, ' ')}</StatusPill>
      </td>
      {showDateColumn && <td className="py-4 pr-4 text-xs text-muted">{fmtDate(t.created_at)}</td>}
      <td
        className={`py-4 text-right font-mono font-extrabold tabular-nums ${
          t.direction === 'in' ? 'text-moss dark:text-lime' : 'text-ink'
        }`}
      >
        {t.direction === 'in' ? '+' : '−'}
        {money(t.amount, t.currency)}
      </td>
      {onViewInstructions && (
        <td className="relative w-10 py-4 pl-2 text-right" onClick={(e) => e.stopPropagation()}>
          {showMenu && (
            <div ref={menuRef} className="relative inline-block text-left">
              <button
                type="button"
                aria-label="Transfer actions"
                onClick={() => setMenuOpen((o) => !o)}
                className="flex h-8 w-8 items-center justify-center rounded-full text-muted transition-colors hover:bg-fog hover:text-ink"
              >
                <span className="text-base font-bold leading-none">⋮</span>
              </button>
              {menuOpen && (
                <div className="absolute right-0 z-20 mt-1 w-52 rounded-2xl border border-line bg-paper p-1.5 shadow-xl">
                  <button
                    type="button"
                    onClick={() => {
                      setMenuOpen(false)
                      onViewInstructions(t)
                    }}
                    className="w-full rounded-xl px-3 py-2 text-left text-xs font-bold text-ink transition-colors hover:bg-spring/60"
                  >
                    View payment instructions
                  </button>
                </div>
              )}
            </div>
          )}
        </td>
      )}
    </tr>
  )
}
