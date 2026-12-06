/* ============================================================
   F&L hooks — useAutoSync (src/hooks/useAutoSync.ts)
   Stale-while-revalidate background sync with in-flight lock,
   5s cooldown, focus/visibility listeners, and optional polling.
   ============================================================ */

import { useCallback, useEffect, useRef, useState } from 'react'

type Options = {
  hasCache?: boolean
  intervalMs?: number
  pollEnabled?: boolean
  cooldownMs?: number
}

export function useAutoSync(
  loadFn: (sync: boolean) => Promise<void>,
  { hasCache = false, intervalMs = 25_000, pollEnabled = true, cooldownMs = 5_000 }: Options = {},
) {
  const [syncing, setSyncing] = useState(false)
  const mountedRef = useRef(true)
  const inFlightRef = useRef(false)
  const queuedForceRef = useRef(false)
  const lastSyncRef = useRef(0)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const run = useCallback(
    async (sync = false, force = false) => {
      if (inFlightRef.current) {
        if (force) queuedForceRef.current = true
        return
      }
      if (!force && sync && Date.now() - lastSyncRef.current < cooldownMs) return

      inFlightRef.current = true
      let nextSync = sync
      if (nextSync && mountedRef.current) setSyncing(true)
      try {
        while (true) {
          try {
            await loadFn(nextSync)
            lastSyncRef.current = Date.now()
          } catch {
            // Callers surface errors inside loadFn; avoid unhandled rejections on timers/listeners.
          }
          if (!queuedForceRef.current || !mountedRef.current) break
          queuedForceRef.current = false
          nextSync = true
          if (mountedRef.current) setSyncing(true)
        }
      } finally {
        inFlightRef.current = false
        if (mountedRef.current) setSyncing(false)
      }
    },
    [loadFn, cooldownMs],
  )

  useEffect(() => {
    let cancelled = false
    const bootstrap = async () => {
      if (!hasCache) await run(false, true)
      if (!cancelled) await run(true, !hasCache)
    }
    void bootstrap()

    const onVisible = () => {
      if (document.visibilityState === 'visible') void run(true, false)
    }
    window.addEventListener('focus', onVisible)
    document.addEventListener('visibilitychange', onVisible)

    return () => {
      cancelled = true
      window.removeEventListener('focus', onVisible)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [run, hasCache])

  useEffect(() => {
    if (!pollEnabled || intervalMs <= 0) return
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void run(true, false)
    }, intervalMs)
    return () => window.clearInterval(timer)
  }, [pollEnabled, intervalMs, run])

  return { run, syncing }
}
