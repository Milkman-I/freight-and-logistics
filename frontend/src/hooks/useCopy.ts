/* ============================================================
   F&L hooks — useCopy (src/hooks/useCopy.ts)
   Shared clipboard helper with per-key 1.8s "Copied" feedback.
   ============================================================ */

import { useCallback, useEffect, useRef, useState } from 'react'

export function useCopy(timeoutMs = 1800) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const timerRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current)
    }
  }, [])

  const copy = useCallback(
    async (text: string, key = 'default') => {
      await navigator.clipboard.writeText(text)
      setCopiedKey(key)
      if (timerRef.current !== null) window.clearTimeout(timerRef.current)
      timerRef.current = window.setTimeout(() => {
        setCopiedKey((cur) => (cur === key ? null : cur))
      }, timeoutMs)
    },
    [timeoutMs],
  )

  return { copiedKey, isCopied: (key = 'default') => copiedKey === key, copy }
}
