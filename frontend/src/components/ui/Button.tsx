import type { ButtonHTMLAttributes } from 'react'

type ButtonVariant = 'primary' | 'lime' | 'secondary' | 'ghost'

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-[#163300] text-[#9FE870] dark:bg-lime dark:text-on-lime hover:-translate-y-0.5',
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
