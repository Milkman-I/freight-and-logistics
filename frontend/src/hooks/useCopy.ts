/* ============================================================
   F&L hooks — useCopy (src/hooks/useCopy.ts)
   Shared clipboard helper with per-key 1.8s "Copied" feedback.
   ============================================================ */

import { useCallback, useEffect, useRef, useState } from 'react'

export function useCopy(timeoutMs = 1800) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const timerRef = useRef<number | null>(null)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      if (timerRef.current !== null) window.clearTimeout(timerRef.current)
    }
  }, [])

  const copy = useCallback(
    async (text: string, key = 'default') => {
      try {
        await navigator.clipboard.writeText(text)
      } catch {
        return false
      }
      if (!mountedRef.current) return true
      setCopiedKey(key)
      if (timerRef.current !== null) window.clearTimeout(timerRef.current)
      timerRef.current = window.setTimeout(() => {
        if (mountedRef.current) {
          setCopiedKey((cur) => (cur === key ? null : cur))
        }
      }, timeoutMs)
      return true
    },
    [timeoutMs],
  )

  const isCopied = useCallback((key = 'default') => copiedKey === key, [copiedKey])

  return { copiedKey, isCopied, copy }
}
