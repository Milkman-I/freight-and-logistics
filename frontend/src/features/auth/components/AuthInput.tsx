import type { ReactNode } from 'react'
import { Icon, ICONS } from '../../../components/icons'

export function AuthInput({
  label,
  labelRight,
  placeholder,
  value,
  onChange,
  type = 'text',
  autoComplete,
  onToggleVisibility,
  reveal,
}: {
  label: string
  labelRight?: ReactNode
  placeholder: string
  value: string
  onChange: (v: string) => void
  type?: string
  autoComplete?: string
  onToggleVisibility?: () => void
  reveal?: boolean
}) {
  const isPassword = type === 'password'
  const shown = isPassword && reveal ? 'text' : type
  return (
    <label className="block">
      <span className="mb-1.5 flex items-center justify-between gap-2">
        <span className="text-xs font-bold text-[#163300]">{label}</span>
        {labelRight}
      </span>
      <span className="relative block">
        <input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          type={shown}
          placeholder={placeholder}
          autoComplete={autoComplete}
          className="h-12 w-full rounded-2xl border border-[#E6EAE4] bg-[#F3F5F0]/75 px-4 text-[15px] text-[#163300] placeholder:text-[#45553B]/55 outline-none transition-all duration-150 focus:border-[#5B8A1E] focus:bg-[#FDFDFC] focus:ring-4 focus:ring-[#9FE870]/30"
        />
        {isPassword && onToggleVisibility && (
          <button
            type="button"
            onClick={onToggleVisibility}
            className="absolute right-3.5 top-1/2 -translate-y-1/2 text-[#45553B] transition-colors hover:text-[#163300]"
            aria-label={reveal ? 'Hide password' : 'Show password'}
          >
            <Icon
              d={reveal ? ICONS.eyeOff : ICONS.eye}
              className="h-[19px] w-[19px]"
              strokeWidth={1.8}
            />
          </button>
        )}
      </span>
    </label>
  )
}
