/* ============================================================
   F&L components — UI primitives (src/components/ui.tsx)
   Pill buttons, inputs, select, section cards, and status pills
   shared by every signed-in surface. Uses theme tokens so the
   app keeps working in light and dark mode.
   ============================================================ */

import { useEffect, useId, useRef, useState } from 'react'
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { currencyFlagUrl } from '../utils/accounts'
import type { Tone } from '../utils/status'

/* ---------- Buttons ---------- */

type ButtonVariant = 'primary' | 'lime' | 'secondary' | 'ghost'

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-[#163300] text-[#9FE870] hover:-translate-y-0.5',
  lime: 'bg-lime text-on-lime hover:-translate-y-0.5',
  secondary: 'border border-line bg-fog text-ink hover:bg-spring',
  ghost: 'text-muted hover:text-ink',
}

export function PillButton({
  variant = 'primary',
  size = 'md',
  className = '',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant
  size?: 'sm' | 'md'
}) {
  const sizeCls = size === 'sm' ? 'h-9 px-4 text-[11px]' : 'h-11 px-6 text-xs'
  return (
    <button
      type="button"
      {...rest}
      className={`inline-flex shrink-0 items-center justify-center gap-2 rounded-full font-bold uppercase tracking-[0.1em] transition-all duration-150 disabled:pointer-events-none disabled:opacity-50 ${sizeCls} ${BUTTON_VARIANTS[variant]} ${className}`}
    />
  )
}

/* ---------- Form fields ---------- */

export function FieldLabel({ children }: { children: ReactNode }) {
  return <span className="mb-1.5 block text-xs font-bold text-ink">{children}</span>
}

export function TextInput({ className = '', ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...rest}
      className={`h-11 w-full rounded-2xl border border-line bg-fog px-4 text-sm text-ink outline-none transition-all duration-150 placeholder:text-muted/70 focus:border-moss focus:bg-paper focus:ring-4 focus:ring-lime/25 ${className}`}
    />
  )
}

export function Select({
  value,
  onChange,
  options,
  className = '',
}: {
  value: string
  onChange: (v: string) => void
  options: { value: string; label: string }[]
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const rootRef = useRef<HTMLDivElement>(null)
  const btnRef = useRef<HTMLButtonElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const listboxId = useId()

  const selectedIndex = Math.max(
    0,
    options.findIndex((o) => o.value === value),
  )

  useEffect(() => {
    if (!open) return
    const onDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    window.addEventListener('pointerdown', onDown)
    return () => window.removeEventListener('pointerdown', onDown)
  }, [open])

  useEffect(() => {
    if (open && listRef.current?.children[active]) {
      listRef.current.children[active].scrollIntoView({ block: 'nearest' })
    }
  }, [active, open])

  const openList = () => {
    if (options.length === 0) return
    setActive(selectedIndex)
    setOpen(true)
  }

  const commit = (i: number) => {
    const opt = options[i]
    if (!opt) {
      setOpen(false)
      return
    }
    onChange(opt.value)
    setOpen(false)
    btnRef.current?.focus()
  }

  function onKey(e: React.KeyboardEvent) {
    if (options.length === 0) return
    if (e.key === 'Escape') {
      if (open) {
        setOpen(false)
        btnRef.current?.focus()
      }
      return
    }
    if (!open) {
      if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key)) {
        e.preventDefault()
        openList()
      }
      return
    }
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => (a + 1) % options.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => (a - 1 + options.length) % options.length)
    } else if (e.key === 'Home') {
      e.preventDefault()
      setActive(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      setActive(options.length - 1)
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      commit(active)
    } else if (e.key === 'Tab') {
      setOpen(false)
    }
  }

  return (
    <div ref={rootRef} className={`relative ${className}`} onKeyDown={onKey}>
      <button
        ref={btnRef}
        type="button"
        onClick={() => (open ? setOpen(false) : openList())}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listboxId}
        className="flex h-11 w-full items-center gap-2 rounded-2xl border border-line bg-fog pl-4 pr-10 text-left text-sm font-semibold text-ink outline-none transition-colors hover:border-moss/50 focus:border-moss focus:ring-4 focus:ring-lime/25"
      >
        <span className="min-w-0 flex-1 truncate">{options[selectedIndex]?.label ?? value}</span>
      </button>
      <svg
        viewBox="0 0 24 24"
        className={`pointer-events-none absolute right-4 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted transition-transform duration-150 ${open ? 'rotate-180' : ''}`}
        fill="none"
        stroke="currentColor"
        strokeWidth={2}
        strokeLinecap="round"
        aria-hidden
      >
        <path d="m6 9 6 6 6-6" />
      </svg>

      {open && (
        <ul
          ref={listRef}
          id={listboxId}
          role="listbox"
          aria-activedescendant={`${listboxId}-${active}`}
          className="absolute left-0 right-0 top-full z-40 mt-2 max-h-64 overflow-auto rounded-2xl border border-line bg-paper p-1.5 shadow-[0_18px_40px_rgba(22,51,0,0.16)]"
        >
          {options.map((o, i) => {
            const sel = o.value === value
            return (
              <li
                key={o.value}
                id={`${listboxId}-${i}`}
                role="option"
                aria-selected={sel}
                onMouseEnter={() => setActive(i)}
                onClick={() => commit(i)}
                className={`flex cursor-pointer items-center justify-between gap-3 rounded-xl px-3.5 py-2.5 text-sm font-semibold transition-colors ${
                  i === active ? 'bg-spring' : ''
                } ${sel ? 'text-ink' : 'text-ink/80'}`}
              >
                <span className="truncate">{o.label}</span>
                {sel && (
                  <svg
                    viewBox="0 0 24 24"
                    className="h-3.5 w-3.5 shrink-0 text-moss"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={2.5}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden
                  >
                    <path d="m5 13 4 4L19 7" />
                  </svg>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

/* ---------- Surfaces ---------- */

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

const TONE_CLS: Record<Tone, string> = {
  ok: 'bg-[#D6F5C0] text-[#2E5B12]',
  warn: 'bg-[#FFE9B8] text-[#8A5A00]',
  bad: 'bg-[#FDD9D7] text-[#9B1C12]',
  neutral: 'border border-line bg-fog text-muted',
  lime: 'bg-lime text-on-lime',
}

export function StatusPill({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-bold capitalize ${TONE_CLS[tone]}`}
    >
      {children}
    </span>
  )
}

const CRYPTO_ICONS: Record<string, { bg: string; fg: string; symbol: string }> = {
  USDC: { bg: '#2775CA', fg: '#FFFFFF', symbol: '$' },
  EURC: { bg: '#2775CA', fg: '#FFFFFF', symbol: '€' },
  USDT: { bg: '#26A17B', fg: '#FFFFFF', symbol: '₮' },
  BRLA: { bg: '#16A34A', fg: '#FFFFFF', symbol: 'R$' },
  USDG: { bg: '#0EA5E9', fg: '#FFFFFF', symbol: 'G' },
  ETH: { bg: '#627EEA', fg: '#FFFFFF', symbol: 'Ξ' },
}

export function CurrencyIcon({
  currency,
  fallback,
  tone = 'spring',
}: {
  currency: string
  fallback: string
  tone?: 'spring' | 'dark'
}) {
  const [imgFailed, setImgFailed] = useState(false)
  const cur = currency.toUpperCase()
  const crypto = CRYPTO_ICONS[cur]
  if (crypto) {
    return (
      <svg
        viewBox="0 0 40 40"
        aria-hidden
        className="h-10 w-10 shrink-0 rounded-full ring-1 ring-line/70"
      >
        <circle cx="20" cy="20" r="20" fill={crypto.bg} />
        <text
          x="20"
          y="21"
          textAnchor="middle"
          dominantBaseline="central"
          fill={crypto.fg}
          fontSize={crypto.symbol.length > 1 ? '13' : '18'}
          fontWeight="800"
          fontFamily="ui-sans-serif, system-ui, sans-serif"
        >
          {crypto.symbol}
        </text>
      </svg>
    )
  }

  const src = currencyFlagUrl(cur)
  if (src && !imgFailed) {
    return (
      <img
        src={src}
        alt=""
        aria-hidden
        onError={() => setImgFailed(true)}
        className="h-10 w-10 shrink-0 rounded-full object-cover ring-1 ring-line/70"
      />
    )
  }
  return (
    <span
      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-xs font-black ${
        tone === 'dark' ? 'bg-[#163300] text-[#9FE870]' : 'bg-spring text-ink'
      }`}
    >
      {fallback}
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

export function EmptyState({ text }: { text: string }) {
  return (
    <div className="mt-5 rounded-2xl border border-dashed border-line bg-fog/60 px-4 py-10 text-center text-sm text-muted">
      {text}
    </div>
  )
}

export function LivePill({ syncing }: { syncing: boolean }) {
  return (
    <span
      className="inline-flex h-10 items-center gap-2 rounded-full border border-line bg-fog px-3.5 text-[11px] font-bold uppercase tracking-[0.08em] text-muted"
      aria-live="polite"
    >
      <span
        className={`h-2 w-2 rounded-full bg-[#5B8A1E] ${syncing ? 'animate-pulse' : ''}`}
        aria-hidden
      />
      {syncing ? 'Auto-syncing' : 'Live'}
    </span>
  )
}

export function PageLoader() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-paper">
      <div className="h-9 w-9 animate-pulse rounded-full bg-[#9FE870]/40" />
    </div>
  )
}
