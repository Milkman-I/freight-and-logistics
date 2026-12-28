import { useState } from 'react'
import { currencyFlagUrl } from '../../utils/accounts'

export function CurrencyIcon({
  currency,
  fallback,
  tone = 'spring',
}: {
  currency: string
  fallback: string
  tone?: 'spring' | 'dark'
}) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  const src = currencyFlagUrl(currency)
  if (src && failedSrc !== src) {
    return (
      <img
        src={src}
        alt=""
        aria-hidden
        onError={() => setFailedSrc(src)}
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
