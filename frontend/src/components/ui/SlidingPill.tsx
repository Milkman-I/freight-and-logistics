/* ============================================================
   F&L UI primitives — SlidingPill (src/components/ui/SlidingPill.tsx)
   Animated lime indicator capsule that slides smoothly between active
   buttons/links inside a dark pill track — including across route mounts.
   ============================================================ */

import { type ReactNode, useLayoutEffect, useRef, useState } from 'react'

type PillRect = { left: number; width: number }

// Remember last indicator rect per group key so route changes slide from the previous tab.
const lastRects = new Map<string, PillRect>()

export type SlidingPillItem = {
  id: string
  label: string
  onClick?: () => void
  dot?: boolean
  testId?: string
}

export function SlidingPill({
  items,
  activeId,
  persistKey,
  ariaLabel,
  className = '',
  itemClassName = '',
  fullWidth = false,
  renderItem,
}: {
  items: readonly SlidingPillItem[]
  activeId: string
  persistKey?: string
  ariaLabel?: string
  className?: string
  itemClassName?: string
  fullWidth?: boolean
  renderItem?: (item: SlidingPillItem, isActive: boolean) => ReactNode
}) {
  const containerRef = useRef<HTMLDivElement>(null)
  const itemRefs = useRef<Map<string, HTMLElement>>(new Map())

  const [rect, setRect] = useState<PillRect | null>(() =>
    persistKey ? (lastRects.get(persistKey) ?? null) : null,
  )
  const [animate, setAnimate] = useState(() =>
    Boolean(persistKey && lastRects.has(persistKey)),
  )

  useLayoutEffect(() => {
    const container = containerRef.current
    const activeEl = itemRefs.current.get(activeId)
    if (!container || !activeEl) return

    const measure = (): PillRect => ({
      left: activeEl.offsetLeft,
      width: activeEl.offsetWidth,
    })

    const next = measure()
    if (persistKey) {
      lastRects.set(persistKey, next)
    }

    const frame = requestAnimationFrame(() => {
      setRect((prev) => {
        if (prev && prev.left === next.left && prev.width === next.width) return prev
        return next
      })
      setAnimate(true)
    })

    const observer = new ResizeObserver(() => {
      const updated = measure()
      if (persistKey) {
        lastRects.set(persistKey, updated)
      }
      setRect((prev) => {
        if (prev && prev.left === updated.left && prev.width === updated.width) return prev
        return updated
      })
    })
    observer.observe(container)
    observer.observe(activeEl)

    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
    }
  }, [activeId, persistKey, items.length])

  const layoutCls = fullWidth
    ? 'grid w-full'
    : 'inline-flex shrink-0 items-center gap-1'

  return (
    <div
      ref={containerRef}
      role={ariaLabel ? 'tablist' : undefined}
      aria-label={ariaLabel}
      style={
        fullWidth
          ? { gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }
          : undefined
      }
      className={`relative rounded-full bg-[#163300] p-1 dark:border dark:border-line ${layoutCls} ${className}`}
    >
      {rect && (
        <span
          aria-hidden
          style={{
            transform: `translate3d(${rect.left}px, 0, 0)`,
            width: `${rect.width}px`,
          }}
          className={`pointer-events-none absolute bottom-1 top-1 left-0 rounded-full bg-[#9FE870] ${
            animate
              ? 'transition-[transform,width] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none'
              : ''
          }`}
        />
      )}

      {items.map((item) => {
        const isActive = item.id === activeId
        const setRef = (el: HTMLElement | null) => {
          if (el) {
            itemRefs.current.set(item.id, el)
          } else {
            itemRefs.current.delete(item.id)
          }
        }

        if (renderItem) {
          return (
            <div key={item.id} ref={setRef} className="relative z-10">
              {renderItem(item, isActive)}
            </div>
          )
        }

        return (
          <button
            key={item.id}
            ref={setRef}
            type="button"
            role={ariaLabel ? 'tab' : undefined}
            aria-selected={ariaLabel ? isActive : undefined}
            aria-current={isActive ? 'page' : undefined}
            onClick={item.onClick}
            className={`relative z-10 inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full px-4 py-2 text-[11px] font-bold uppercase tracking-[0.08em] transition-colors duration-200 ${
              isActive ? 'text-[#163300]' : 'text-[#E9F5DF] hover:text-[#9FE870]'
            } ${itemClassName}`}
          >
            <span>{item.label}</span>
            {item.dot && !isActive && (
              <span className="h-1.5 w-1.5 rounded-full bg-[#9FE870]" aria-hidden />
            )}
          </button>
        )
      })}
    </div>
  )
}
