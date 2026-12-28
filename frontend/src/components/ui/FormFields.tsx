import { useEffect, useId, useRef, useState } from 'react'
import type { InputHTMLAttributes, KeyboardEvent, ReactNode } from 'react'
import { Icon, ICONS } from '../icons'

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

export type SelectOption = {
  value: string
  label: string
  icon?: string
}

function OptionIcon({ src }: { src?: string }) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  if (!src || failedSrc === src) return null
  return (
    <img
      src={src}
      alt=""
      aria-hidden
      onError={() => setFailedSrc(src)}
      className="h-5 w-5 shrink-0 rounded-full object-cover ring-1 ring-line/60"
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
  options: SelectOption[]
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
  const selectedOption = options[selectedIndex]

  useEffect(() => {
    if (!open) return
    const onDown = (e: PointerEvent) => {
      if (e.target instanceof Node && !rootRef.current?.contains(e.target)) setOpen(false)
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

  function onKey(e: KeyboardEvent) {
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
        className="flex h-11 w-full items-center gap-2.5 rounded-2xl border border-line bg-fog pl-3.5 pr-10 text-left text-sm font-semibold text-ink outline-none transition-colors hover:border-moss/50 focus:border-moss focus:ring-4 focus:ring-lime/25"
      >
        <OptionIcon src={selectedOption?.icon} />
        <span className="min-w-0 flex-1 truncate">{selectedOption?.label ?? value}</span>
      </button>
      <Icon
        d={ICONS.chevronDown}
        strokeWidth={2}
        className={`pointer-events-none absolute right-4 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted transition-transform duration-150 ${open ? 'rotate-180' : ''}`}
      />

      {open && (
        <ul
          ref={listRef}
          id={listboxId}
          role="listbox"
          aria-activedescendant={`${listboxId}-${active}`}
          className="absolute left-0 right-0 top-full z-40 mt-2 max-h-56 overflow-y-auto overscroll-contain rounded-2xl border border-line bg-paper p-1.5 shadow-[0_18px_40px_rgba(22,51,0,0.16)]"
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
                className={`flex cursor-pointer items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition-colors ${
                  i === active ? 'bg-spring' : ''
                } ${sel ? 'text-ink' : 'text-ink/80'}`}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <OptionIcon src={o.icon} />
                  <span className="truncate">{o.label}</span>
                </span>
                {sel && (
                  <Icon
                    d={ICONS.check}
                    strokeWidth={2.5}
                    className="h-3.5 w-3.5 shrink-0 text-moss"
                  />
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
